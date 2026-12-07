"""Configure a 3479.52 MHz NR lab waveform with 15 kHz SCS and 10 MHz bandwidth.

This custom case-A/L4 profile retains beam options 0-3 and the stored SIB1 payload.
The NR5G deployment stays at its preset value, which rejects L8. It is not a
band-specific n77/n78 cell configuration.
"""

import argparse
import csv
import ipaddress
import json
import logging
from pathlib import Path
import re
import sys
from typing import Any

from RsSmw import RsSmw


SMW_IP = "172.16.41.119"
SIB1_DATA_LIST = "/var/user/sampleSib1_n25.dm_iqd"
PADDED_SIB1_DATA_LIST = "/var/user/SIB1_padded.dm_iqd"
RF_FREQUENCY_HZ = 3_479_520_000
RF_LEVEL_DBM = -60.0
CELL_ID = 400
SSB_INDEX = 0
SSB_BURST_PERIOD_MS = 20
CHANNEL_BANDWIDTH_MHZ = 10
CARRIER_RBS = 52
SUBCARRIER_SPACING_HZ = 15_000
POINT_A_OFFSET_HZ = -(CARRIER_RBS * 12 * SUBCARRIER_SPACING_HZ) // 2
SSB_RB_OFFSET = (CARRIER_RBS - 20) // 2
CORESET_ZERO = 7
CORESET_RBS = 48
CORESET_SSB_OFFSET_RBS = 16
BWP_RB_OFFSET = SSB_RB_OFFSET - CORESET_SSB_OFFSET_RBS
SEARCH_SPACE_ZERO = 4
TRANSPORT_BLOCK_BITS = 984
TIMEOUT_MS = 180_000
LOG_FILE = Path(__file__).with_name("smw_sib1_15khz_3479p52MHz.log")
NR = "SOURce1:BB:NR5G"
CELL = f"{NR}:NODE:CELL0"
SSB = f"{CELL}:SSPBch0"
BWP = f"{NR}:UBWP:USER0:CELL0:DL:BWP0"
TRIGGER_MODE = "ARETrigger"
TRIGGER_SOURCE = "EGT1"
REFERENCE_BANDWIDTH_HZ = CORESET_RBS * 12 * 15_000


def transport_block_sizes(info: Any) -> list[int]:
    """Read TBS from JSON object keys or name/value tree nodes."""
    sizes: list[int] = []

    def normalized(value: str) -> str:
        return "".join(character for character in value.lower() if character.isalnum())

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if normalized(key) in {"transportblocksize", "tbs"}:
                    sizes.append(int(child))
                else:
                    visit(child)
            label = value.get("name", value.get("Name", ""))
            if normalized(str(label)) in {"transportblocksize", "tbs"}:
                sizes.append(int(value.get("value", value.get("Value"))))
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(info)
    return sizes


def check_transport_block(info_text: str) -> None:
    sizes = transport_block_sizes(json.loads(info_text))
    if sizes != [TRANSPORT_BLOCK_BITS]:
        raise RuntimeError(
            f"Expected one 984-bit transport block, found {sizes}. "
            "Inspect the PDSCH INFO response in the log; RF remains off."
        )


class Instrument:
    def __init__(self, driver: RsSmw):
        self.driver = driver

    def write(self, command: str) -> None:
        logging.info("WRITE %s", command)
        try:
            self.driver.utilities.write_str_with_opc(command)
            self.driver.utilities.check_status()
        except Exception as error:
            raise RuntimeError(f"Command failed: {command}: {error}") from error

    def query(self, command: str) -> str:
        logging.info("QUERY %s", command)
        response = self.driver.utilities.query_str(command).strip().strip('"')
        logging.info("RESPONSE %s", response)
        return response

    def expect_number(self, command: str, expected: float) -> None:
        actual = float(self.query(command))
        if abs(actual - expected) > 1e-6:
            raise RuntimeError(f"{command} returned {actual}, expected {expected}.")


def read_payload(instrument: Instrument, path: str) -> str:
    """Read the native R&S list's bit length and packed, MSB-first data."""
    if not path.lower().endswith(".dm_iqd") or any(
        character in path for character in ("\r", "\n", "://", "\x00")
    ):
        raise ValueError("Use an instrument-local .dm_iqd path, not an FTP URL.")
    escaped = path.replace("'", "''")
    data = instrument.driver.utilities.query_bin_block(f"MMEMory:DATA? '{escaped}'")
    length = re.search(rb"\{DATA BITLENGTH:(\d+)\}", data)
    record = re.search(rb"\{DATA LIST-(\d+):#", data)
    if not data.startswith(b"{TYPE:SMU-DL}") or length is None or record is None:
        raise ValueError("Unsupported R&S data-list format; original file was not modified.")
    bit_count = int(length.group(1))
    if not 0 < bit_count <= TRANSPORT_BLOCK_BITS:
        raise ValueError(f"List has {bit_count} bits; configured transport block is 984 bits.")
    byte_count = (bit_count + 7) // 8
    stored_bytes = int(record.group(1)) - 1
    if stored_bytes not in {byte_count, ((byte_count + 1) // 2) * 2}:
        raise ValueError("Native data-list record length does not match its bit length.")
    start = record.end()
    packed = data[start:start + stored_bytes]
    if len(packed) != stored_bytes or data[start + stored_bytes:start + stored_bytes + 1] != b"}":
        raise ValueError("Native data-list data is incomplete.")
    bits = "".join(f"{byte:08b}" for byte in packed)[:bit_count]
    logging.info("Read %s: %s bits; zero padding required: %s", path, bit_count, 984 - bit_count)
    return bits


def prepare_payload(instrument: Instrument, path: str, bits: str) -> str:
    """Reuse a verified padded list, creating it only when absent."""
    if not bits or set(bits) - {"0", "1"} or len(bits) > TRANSPORT_BLOCK_BITS:
        raise ValueError("Expected between 1 and 984 payload bits.")
    if len(bits) < TRANSPORT_BLOCK_BITS:
        padded = bits.ljust(TRANSPORT_BLOCK_BITS, "0")
        path = PADDED_SIB1_DATA_LIST
        catalog = next(csv.reader([instrument.query("MMEMory:CATalog? '/var/user'")]))
        if len(catalog) < 2:
            raise RuntimeError("Cannot determine whether the padded SIB1 file exists.")
        filenames = {next(csv.reader([entry]))[0] for entry in catalog[2:] if entry}
        if Path(path).name in filenames or path in filenames:
            if read_payload(instrument, path) != padded:
                raise RuntimeError(f"Existing padded SIB1 {path} does not match the source; not overwritten.")
        else:
            instrument.write(f"SOURce1:BB:DM:DLISt:SELect '{path}'")
            instrument.write("SOURce1:BB:DM:DLISt:DATA " + ",".join(padded))
            instrument.write(f"SOURce1:BB:DM:DLISt:POINts {TRANSPORT_BLOCK_BITS}")
    select_payload(instrument, path)
    return path


def select_payload(instrument: Instrument, path: str) -> None:
    """Select an existing list with baseband off, then leave baseband off."""
    escaped = path.replace("'", "''")
    instrument.write(f"{NR}:STATe OFF")
    instrument.write(f"SOURce1:BB:DM:DLISt:SELect '{escaped}'")
    instrument.expect_number("SOURce1:BB:DM:DLISt:POINts?", TRANSPORT_BLOCK_BITS)
    instrument.write(f"{NR}:UBWP:USER0:DSCH:DATA DLISt")
    instrument.write(f"{NR}:UBWP:USER0:DSCH:DLISt '{escaped.removesuffix('.dm_iqd')}'")
    source = instrument.query(f"{NR}:UBWP:USER0:DSCH:DATA?")
    if source.upper() not in {"DLIS", "DLIST"}:
        raise RuntimeError(f"Expected data-list source, received {source}.")
    selected = instrument.query(f"{NR}:UBWP:USER0:DSCH:DLISt?").strip("'\"")
    if selected.removesuffix(".dm_iqd") != path.removesuffix(".dm_iqd"):
        raise RuntimeError(f"Data-list filename was not retained: {selected!r}, expected {path!r}.")


def check_firmware(identity: str) -> None:
    fields = identity.split(",")
    if len(fields) < 4 or "SMW200A" not in fields[1].upper():
        raise RuntimeError(f"Expected an SMW200A, received: {identity}")
    match = re.match(r"\s*(\d+)\.(\d+)\.(\d+)\.(\d+)", fields[3])
    if match is None:
        raise RuntimeError(f"Cannot determine firmware version from: {identity}")
    if tuple(int(part) for part in match.groups()) < (4, 70, 26, 51):
        raise RuntimeError("The supplied guide requires firmware >= 4.70.026.51.")


def monitoring_slots(beam_index: int) -> tuple[int, int]:
    """TS 38.213 table 13-11 index 4: O=5, M=1, mu=0, even SFN."""
    if beam_index not in range(4):
        raise ValueError("This profile supports SSB indices 0 through 3.")
    first = 5 + beam_index
    return first, first + 1


def scheduling_group(subframe: int) -> str:
    return f"{NR}:SCHed:CELL0:SUBF{subframe}:USER0:BWPart0"


def configuration_commands(beam_index: int = SSB_INDEX) -> list[str]:
    """Build a 10 MHz, 15/15 kHz case-A/L4 and table-13-1 configuration."""
    slots = monitoring_slots(beam_index)
    if not 0 <= BWP_RB_OFFSET <= CARRIER_RBS - CORESET_RBS:
        raise ValueError("CORESET0/BWP does not fit inside the carrier.")
    positions = format(8 >> beam_index, "04b")
    commands = [
        "OUTPut1:STATe OFF",
        "SOURce1:IQ:STATe OFF",
        f"{NR}:STATe OFF",
        f"{NR}:PRESet",
        f"{NR}:LINK DOWN",
        f"{NR}:TRIGger:SOURce {TRIGGER_SOURCE}",
        f"{NR}:TRIGger:SEQuence {TRIGGER_MODE}",
        f"{NR}:OUTPut:SEQLen 2",
        f"{CELL}:CELLid {CELL_ID}",
        f"{CELL}:CBW BW{CHANNEL_BANDWIDTH_MHZ}",
        f"{CELL}:TXBW:S15K:USE ON",
        f"{BWP}:SCSPacing N15",
        f"{CELL}:TXBW:S30K:USE OFF",
        f"{CELL}:TXBW:POINta {POINT_A_OFFSET_HZ}",
        f"{CELL}:TXBW:S15K:OFFSet 0",
        f"{NR}:NODE:RFPHase:MODE MANual",
        f"{CELL}:PCFReq {RF_FREQUENCY_HZ}",
        f"{CELL}:TAPos 2",
        f"{SSB}:SCSPacing N15",
        f"{SSB}:CASE A",
        f"{SSB}:L L4",
        f"{SSB}:POSition:PATTern #B{positions},4",
        f"{SSB}:BSPeriodicty BS{SSB_BURST_PERIOD_MS}",
        f"{SSB}:RBOFfset {SSB_RB_OFFSET}",
        f"{SSB}:SCOFfset 0",
        f"{SSB}:STATe ON",
        f"{SSB}:CCODing:STATe ON",
        f"{SSB}:MIB:STATe OFF",
        f"{SSB}:MIB:SCSC N15_60",
        f"{SSB}:MIB:ASOF:STATe ON",
        f"{SSB}:MIB:CSZero {CORESET_ZERO}",
        f"{SSB}:MIB:SSZero {SEARCH_SPACE_ZERO}",
        f"{SSB}:MIB:CBARred NBAR",
        f"{NR}:UBWP:NUSer 1",
        f"{BWP}:RBNumber {CORESET_RBS}",
        f"{BWP}:RBOFfset {BWP_RB_OFFSET}",
        f"{BWP}:PDSCh:DMTA:APINdex 2",
        f"{NR}:SCHeduling:MODE AUTO",
        f"{NR}:SCHeduling:RSSPace OFF",
    ]
    commands.extend(f"{scheduling_group(sf)}:NALLoc 0" for sf in range(20))
    for subframe in slots:
        group = scheduling_group(subframe)
        allocation = f"{group}:ALLoc0"
        dci = f"{allocation}:CS:DCI0"
        commands.extend([
            f"{group}:NALLoc 1",
            f"{allocation}:CONTent COReset",
            f"{allocation}:SLOT 0",
            f"{allocation}:SYMoffset 0",
            f"{allocation}:SYMNumber 1",
            f"{allocation}:RBNumber {CORESET_RBS}",
            f"{allocation}:RBOFfset 0",
            f"{allocation}:POWer 0",
            f"{allocation}:REPetitions OFF",
            f"{allocation}:STATe ON",
            f"{allocation}:CS:ID 0",
            f"{allocation}:CS:DCCes:STATe 0",
            f"{allocation}:CS:NDCI 1",
            f"{dci}:CPDSch OFF",
            f"{dci}:USAGe SI",
            f"{dci}:RNTI 65535",
            f"{dci}:FMT F10",
            f"{dci}:SSP CSS0",
            f"{dci}:AGGLevel AL8",
            f"{dci}:INDex 0",
            f"{dci}:FRDRes 432",
            f"{dci}:TIDRes 0",
            f"{dci}:VTPRb OFF",
            f"{dci}:TB1:MCS 6",
            f"{dci}:TB1:RV 0",
            f"{dci}:SIINd OFF",
            f"{dci}:CPDSch ON",
        ])
    commands.extend([
        f"{NR}:UBWP:USER0:DSCH:CCODing:STATe ON",
        f"{NR}:OUTPut:POWer:MODE PSDConst",
        f"{NR}:OUTPut:POWer:RSBW {REFERENCE_BANDWIDTH_HZ}",
        f"SOURce1:FREQuency:CW {RF_FREQUENCY_HZ}",
        f"SOURce1:POWer:LEVel:IMMediate:AMPLitude {RF_LEVEL_DBM}",
    ])
    return commands


def expect_token(instrument: Instrument, command: str, expected: str) -> None:
    actual = instrument.query(command)
    if actual.upper() != expected.upper():
        raise RuntimeError(f"{command} returned {actual!r}, expected {expected!r}.")


def verify_configuration(instrument: Instrument, beam_index: int) -> None:
    trigger_mode = instrument.query(f"{NR}:TRIGger:SEQuence?").upper()
    if trigger_mode not in {TRIGGER_MODE.upper(), "ARET"}:
        raise RuntimeError(f"Expected {TRIGGER_MODE} trigger mode, received {trigger_mode}.")
    trigger_source = instrument.query(f"{NR}:TRIGger:SOURce?").upper()
    if trigger_source != TRIGGER_SOURCE:
        raise RuntimeError(f"Expected {TRIGGER_SOURCE} trigger source, received {trigger_source}.")
    for command, expected in (
        (f"{NR}:STATe?", 1),
        (f"{NR}:OUTPut:SEQLen?", 2),
        (f"{CELL}:CELLid?", CELL_ID),
        (f"{CELL}:TXBW:S15K:USE?", 1),
        (f"{CELL}:TXBW:S30K:USE?", 0),
        (f"{CELL}:TXBW:S15K:NRB?", CARRIER_RBS),
        (f"{CELL}:TXBW:POINta?", POINT_A_OFFSET_HZ),
        (f"{CELL}:TXBW:S15K:OFFSet?", 0),
        (f"{BWP}:RBNumber?", CORESET_RBS),
        (f"{BWP}:RBOFfset?", BWP_RB_OFFSET),
        (f"{SSB}:RBOFfset?", SSB_RB_OFFSET),
        (f"{SSB}:SCOFfset?", 0),
        (f"{SSB}:DFReq?", 0),
        (f"{SSB}:MIB:CSZero?", CORESET_ZERO),
        (f"{SSB}:MIB:SSZero?", SEARCH_SPACE_ZERO),
        (f"{SSB}:MIB:SFOFfset?", 0),
        (f"{NR}:OUTPut:POWer:RSBW?", REFERENCE_BANDWIDTH_HZ),
        ("SOURce1:FREQuency:CW?", RF_FREQUENCY_HZ),
        (f"{CELL}:PCFReq?", RF_FREQUENCY_HZ),
        ("SOURce1:POWer:LEVel:IMMediate:AMPLitude?", RF_LEVEL_DBM),
    ):
        instrument.expect_number(command, expected)
    for command, token in (
        (f"{CELL}:CBW?", "BW10"), (f"{SSB}:SCSPacing?", "N15"),
        (f"{SSB}:CASE?", "A"), (f"{SSB}:L?", "L4"),
        (f"{BWP}:SCSPacing?", "N15"),
        (f"{SSB}:MIB:SCSC?", "N15_60"),
        (f"{SSB}:BSPeriodicty?", f"BS{SSB_BURST_PERIOD_MS}"),
    ):
        expect_token(instrument, command, token)
    pattern, width = next(csv.reader([instrument.query(f"{SSB}:POSition:PATTern?")]))
    pattern = pattern.strip().upper()
    base = {"#H": 16, "#B": 2}.get(pattern[:2])
    if base is None or int(width) != 4 or int(pattern[2:], base) != 8 >> beam_index:
        raise RuntimeError("The SSB beam mask does not match the requested beam index.")
    for subframe in monitoring_slots(beam_index):
        group = scheduling_group(subframe)
        coreset = f"{group}:ALLoc0"
        if instrument.query(f"{coreset}:CONTent?").upper() not in {"COR", "CORESET"}:
            raise RuntimeError(f"No CORESET in subframe {subframe}.")
        for field, expected in (
            ("SLOT", 0), ("SYMoffset", 0), ("SYMNumber", 1),
            ("RBNumber", 48), ("RBOFfset", 0), ("STATe", 1),
            ("CS:ID", 0), ("CS:DCI0:CPDSch", 1),
        ):
            instrument.expect_number(f"{coreset}:{field}?", expected)
        instrument.expect_number(f"{group}:RESulting:NALLoc?", 1)
        pdsch = f"{group}:RESulting:ALLoc0"
        if instrument.query(f"{pdsch}:CONTent?").upper() not in {"PDS", "PDSC", "PDSCH"}:
            raise RuntimeError(f"No generated PDSCH in subframe {subframe}.")
        for field, expected in (
            ("SLOT", 0), ("SYMoffset", 2), ("SYMNumber", 12),
            ("RBOFfset", 0), ("RBNumber", 10), ("CW0:PHYSbits", 2160),
        ):
            instrument.expect_number(f"{pdsch}:{field}?", expected)
        check_transport_block(instrument.query(f"{pdsch}:INFO?"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ip", default=SMW_IP)
    parser.add_argument("--data-list", default=SIB1_DATA_LIST)
    parser.add_argument("--beam-index", type=int, choices=range(4), default=SSB_INDEX,
                        help="SSB index 0-3 within the four-position burst")
    parser.add_argument("--dry-run", action="store_true", help="Print SCPI without connecting")
    parser.add_argument("--rf-on", action="store_true", help="Compatibility option; RF is now enabled by default")
    args = parser.parse_args()
    ipaddress.IPv4Address(args.ip)
    if not -145 <= RF_LEVEL_DBM <= 0:
        raise ValueError("RF_LEVEL_DBM must be between -145 and 0 dBm.")
    if not 3_000_000_000 < RF_FREQUENCY_HZ <= 6_000_000_000:
        raise ValueError("This variant requires 3 GHz < RF frequency <= 6 GHz.")
    commands = configuration_commands(args.beam_index)
    slots = monitoring_slots(args.beam_index)
    print(f"{RF_FREQUENCY_HZ / 1_000_000:g} MHz, 15 kHz SCS, 10 MHz, PCI {CELL_ID}, beam {args.beam_index}, 20 ms SSB period.")
    print("Custom lab waveform: case A/L4 with 15 kHz SSB, not a band-specific n77/n78 profile.")
    print(f"PDCCH/PDSCH slots {slots[0]} and {slots[1]} in even frames ({slots[0]} and {slots[1]} ms).")
    print("The stored SIB1 advertises n25; its band must agree with your chosen RF frequency.")
    print("SSB is centered on RF. The unchanged sample SIB1 advertises offsetToPointA=18,")
    print(f"but this centered waveform requires offsetToPointA={SSB_RB_OFFSET} at 15 kHz.")
    if args.dry_run:
        print("\n".join(commands))
        print(f"Read {args.data_list}; reuse {PADDED_SIB1_DATA_LIST} or create it if absent when padding is needed.")
        print(f"{NR}:STATe ON")
        print("Verify 15 kHz numerology, MIB, beam mask, both channels, and transport-block size.")
        print("SOURce1:IQ:STATe ON")
        print("OUTPut1:STATe ON")
        print("Verify I/Q modulation and RF state are both ON.")
        print("RF and Mod after verification: ON")
        return 0
    logging.basicConfig(filename=LOG_FILE, level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", force=True)
    driver = RsSmw(f"TCPIP::{args.ip}::5025::SOCKET", id_query=True, reset=False,
                   options="SelectVisa='socket'")
    instrument = Instrument(driver)
    changed = False
    successful = False
    try:
        driver.utilities.visa_timeout = TIMEOUT_MS
        driver.utilities.opc_timeout = TIMEOUT_MS
        print(driver.utilities.idn_string)
        check_firmware(driver.utilities.idn_string)
        if not re.search(r"\b(?:SMW-)?K144\b", instrument.query("*OPT?"), re.IGNORECASE):
            raise RuntimeError("SMW-K144 is required.")
        bits = read_payload(instrument, args.data_list)
        print(f"Stored SIB1: {len(bits)} bits; padding: {TRANSPORT_BLOCK_BITS - len(bits)} bits.")
        changed = True
        for command in commands:
            instrument.write(command)
        selected = prepare_payload(instrument, args.data_list, bits)
        if read_payload(instrument, selected) != bits.ljust(TRANSPORT_BLOCK_BITS, "0"):
            raise RuntimeError("Stored padded payload does not match the original SIB1.")
        instrument.write(f"{NR}:STATe ON")
        verify_configuration(instrument, args.beam_index)
        instrument.write("SOURce1:IQ:STATe ON")
        instrument.write("OUTPut1:STATe ON")
        instrument.expect_number("SOURce1:IQ:STATe?", 1)
        instrument.expect_number("OUTPut1:STATe?", 1)
        successful = True
        print("15 kHz configuration verified; RF ON, Mod ON.")
        print(f"Selected SIB1: {selected}; original file unchanged. Log: {LOG_FILE}")
        return 0
    finally:
        if changed and not successful:
            for command in ("OUTPut1:STATe OFF", "SOURce1:IQ:STATe OFF"):
                try:
                    instrument.write(command)
                except Exception:
                    logging.exception("Output shutdown could not be confirmed.")
                    print("WARNING: Check RF output locally; shutdown could not be confirmed.", file=sys.stderr)
        driver.close()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        logging.exception("15 kHz SIB1 configuration failed")
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)
