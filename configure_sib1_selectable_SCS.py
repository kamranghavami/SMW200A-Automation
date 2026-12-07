"""Configure SMW200A SIB1 with selectable SSB center frequency and 15 or 30 kHz SCS.

Enter SSB_CENTER_FREQUENCY_MHZ in MHz (for example 3479.52 or 884.55).
For every stage, the RF carrier is derived from the instrument's cell and SSB
frequency offsets. The resulting SSB center is verified before enabling RF.
Set SUBCARRIER_SPACING_KHZ: 30 selects 30 MHz bandwidth and Case C;
15 selects the 10 MHz custom lab profile and always uses Case A.
Both spacings use L4 at or below 3 GHz and L8 above 3 GHz.
ENABLE_ALL_8_BEAMS enables every index of that pattern; otherwise
SINGLE_BEAM_INDEX selects one. ENABLE_SSB_POWER_STEP lowers successive indices
by 1 dB in all-beams mode.

The stored SIB1 payload is unchanged; waveform settings do not update its ASN.1
fields. The 15 kHz profile is not a band-specific n77/n78 cell configuration.
"""

import argparse
import csv
import ipaddress
import json
import logging
import math
import re
import socket
import sys
import time
from pathlib import Path
from typing import Any

from RsSmw import RsSmw


SUBCARRIER_SPACING_KHZ = 30  # Select 15 (Case A, 10 MHz) or 30 (Case C, 30 MHz).
if SUBCARRIER_SPACING_KHZ not in (15, 30):
    raise ValueError("SUBCARRIER_SPACING_KHZ must be 15 or 30.")

SMW_IP = "172.16.41.119"
SIB1_DATA_LIST = "/var/user/sampleSib1_n25.dm_iqd"
PADDED_SIB1_DATA_LIST = "/var/user/SIB1_padded.dm_iqd"
SSB_CENTER_FREQUENCY_MHZ = 3479.52
# Whole hertz for SCPI writes and readback comparisons.
SSB_CENTER_FREQUENCY_HZ = round(SSB_CENTER_FREQUENCY_MHZ * 1_000_000)
if not 0 < SSB_CENTER_FREQUENCY_HZ <= 6_000_000_000:
    raise ValueError("SSB_CENTER_FREQUENCY_MHZ must be greater than 0 and at most 6000.")
RF_LEVEL_DBM = -60.0
CELL_ID = 400
# Enables every SSB position: four for L4, eight for L8.
ENABLE_ALL_8_BEAMS = True
# SSB index transmitted when ENABLE_ALL_8_BEAMS is False (0-3 for L4, 0-7 for L8).
SINGLE_BEAM_INDEX = 0
ENABLE_SSB_POWER_STEP = True
CLOSE_DIALOGS_WHILE_CONFIGURING = False
RESTART_IF_L8_LOADED = False
RESTART_TIMEOUT_S = 600
SCPI_PORT = 5025
CHANNEL_BANDWIDTH_MHZ = 10 if SUBCARRIER_SPACING_KHZ == 15 else 30
SSB_CASE = "A" if SUBCARRIER_SPACING_KHZ == 15 else "C"
SSB_BURST_PERIOD_MS = 20
SSB_LENGTH = 8 if SSB_CENTER_FREQUENCY_HZ > 3_000_000_000 else 4
SSB_POSITIONS = "1" * SSB_LENGTH if ENABLE_ALL_8_BEAMS else "".join("1" if i == SINGLE_BEAM_INDEX else "0" for i in range(SSB_LENGTH))
SSB_POWER_STEP_DB = 1.0
SSB_POWER_STEP_ACTIVE = ENABLE_ALL_8_BEAMS and ENABLE_SSB_POWER_STEP
SSB_INDICES = tuple(range(SSB_LENGTH)) if ENABLE_ALL_8_BEAMS else (SINGLE_BEAM_INDEX,)
SLOTS_PER_SUBFRAME = SUBCARRIER_SPACING_KHZ // 15
# Search Space Zero 4: O=5 ms, M=1; monitor n0 and n0 + 1, counted across the
# 20 ms sequence. At 15 kHz, slots 10-13 (beams 4-7) fall in the odd frame.
CORESET_SLOTS = tuple(sorted({5 * SLOTS_PER_SUBFRAME + beam + offset for beam in SSB_INDICES for offset in (0, 1)}))
SSB_RB_OFFSET = 16 if SUBCARRIER_SPACING_KHZ == 15 else 29
BWP_RB_OFFSET = 0 if SUBCARRIER_SPACING_KHZ == 15 else 17
CORESET_ZERO = 7 if SUBCARRIER_SPACING_KHZ == 15 else 10
CORESET_RBS = 48
MIB_COMMON_SCS = "N15_60" if SUBCARRIER_SPACING_KHZ == 15 else "N30_120"
REFERENCE_BANDWIDTH_HZ = CORESET_RBS * 12 * SUBCARRIER_SPACING_KHZ * 1000
# Only the 15 kHz profile explicitly sets the carrier grid; 30 kHz uses preset values.
CARRIER_RBS_15KHZ = 52
POINT_A_OFFSET_15KHZ_HZ = -(CARRIER_RBS_15KHZ * 12 * 15_000) // 2
CONFIGURATION_STAGE = 3
TRANSPORT_BLOCK_BITS = 984
TIMEOUT_MS = 180_000
LOG_FILE = Path(__file__).with_name(f"smw_sib1_selectable_{SUBCARRIER_SPACING_KHZ}kHz.log")
NR = "SOURce1:BB:NR5G"
CELL = f"{NR}:NODE:CELL0"
SSB = f"{CELL}:SSPBch0"
BWP = f"{NR}:UBWP:USER0:CELL0:DL:BWP0"
TRIGGER_MODE = "ARETrigger"
TRIGGER_SOURCE = "EGT1"


def scheduling_group(subframe: int) -> str:
    return f"{NR}:SCHed:CELL0:SUBF{subframe}:USER0:BWPart0"


def coreset_occasions() -> tuple[tuple[int, int, int], ...]:
    occasions = []
    allocation_counts: dict[int, int] = {}
    for frame_slot in CORESET_SLOTS:
        subframe, slot = divmod(frame_slot, SLOTS_PER_SUBFRAME)
        index = allocation_counts.get(subframe, 0)
        occasions.append((subframe, slot, index))
        allocation_counts[subframe] = index + 1
    return tuple(occasions)


def ssb_beam_amplitude(beam_index: int) -> float:
    """Convert the per-beam dB step to the AP-map's linear voltage amplitude."""
    return round(10 ** (-beam_index * SSB_POWER_STEP_DB / 20), 3)


def ssb_beam_power_commands() -> list[str]:
    # The preset uses Cartesian AP-map coordinates; IMAGinary stays 0.
    if not SSB_POWER_STEP_ACTIVE:
        return []
    return [
        f"{SSB}:POSition:APMap{beam}:COL0:ROW0:REAL {ssb_beam_amplitude(beam):.3f}"
        for beam in SSB_INDICES
    ]


def carrier_grid_commands() -> list[str]:
    """Keep the 30 kHz preset grid; explicitly select the 15 kHz carrier grid."""
    if SUBCARRIER_SPACING_KHZ == 30:
        return []
    return [
        f"{CELL}:TXBW:S15K:USE ON",
        f"{BWP}:SCSPacing N15",
        f"{CELL}:TXBW:S30K:USE OFF",
        f"{CELL}:TXBW:POINta {POINT_A_OFFSET_15KHZ_HZ}",
        f"{CELL}:TXBW:S15K:OFFSet 0",
    ]


def basic_nr_commands() -> list[str]:
    """Use the NR5G preset's default waveform without custom SIB1 scheduling."""
    return [
        "OUTPut1:STATe OFF",
        "SOURce1:IQ:STATe OFF",
        f"{NR}:STATe OFF",
        f"{NR}:PRESet",
        f"{NR}:LINK DOWN",
        f"{NR}:TRIGger:SOURce {TRIGGER_SOURCE}",
        f"{NR}:TRIGger:SEQuence {TRIGGER_MODE}",
        f"{NR}:OUTPut:POWer:MODE AVG",
        f"SOURce1:POWer:LEVel:IMMediate:AMPLitude {RF_LEVEL_DBM}",
    ]


def sib1_preparation_commands() -> list[str]:
    """Restore carrier prerequisites without changing deployment or scheduling."""
    return basic_nr_commands() + [
        f"{NR}:OUTPut:SEQLen 2",
        f"{CELL}:CELLid {CELL_ID}",
        f"{CELL}:CBW BW{CHANNEL_BANDWIDTH_MHZ}",
        *carrier_grid_commands(),
        f"{CELL}:TAPos 2",
    ]


def configuration_commands() -> list[str]:
    """Use guide-era SCPI commands independently of driver setter availability."""
    if not ENABLE_ALL_8_BEAMS and not 0 <= SINGLE_BEAM_INDEX < SSB_LENGTH:
        raise ValueError(f"SINGLE_BEAM_INDEX must be 0-{SSB_LENGTH - 1} for L{SSB_LENGTH}, received {SINGLE_BEAM_INDEX}.")
    if SUBCARRIER_SPACING_KHZ == 15 and not 0 <= BWP_RB_OFFSET <= CARRIER_RBS_15KHZ - CORESET_RBS:
        raise ValueError("CORESET0/BWP does not fit inside the carrier.")
    commands = [
        "OUTPut1:STATe OFF",
        "SOURce1:IQ:STATe OFF",
        f"{NR}:STATe OFF",
        f"{NR}:PRESet",
        f"{NR}:LINK DOWN",
    ]
    if SSB_LENGTH == 8:
        # RF/PCFReq do not select the NR5G deployment required by L8.
        commands.append(f"{CELL}:CARDeply FR1GT3")
    commands.extend([
        f"{NR}:TRIGger:SOURce {TRIGGER_SOURCE}",
        f"{NR}:TRIGger:SEQuence {TRIGGER_MODE}",
        f"{NR}:OUTPut:SEQLen 2",
        f"{NR}:SCHeduling:MODE AUTO",
        f"{NR}:SCHeduling:RSSPace OFF",
        f"{CELL}:CELLid {CELL_ID}",
        f"{CELL}:CBW BW{CHANNEL_BANDWIDTH_MHZ}",
        *carrier_grid_commands(),
        f"{CELL}:TAPos 2",
        f"{SSB}:SCSPacing N{SUBCARRIER_SPACING_KHZ}",
        f"{SSB}:CASE {SSB_CASE}",
        f"{SSB}:L L{SSB_LENGTH}",
        f"{SSB}:POSition:PATTern #B{SSB_POSITIONS},{SSB_LENGTH}",
        f"{SSB}:BSPeriodicty BS{SSB_BURST_PERIOD_MS}",
        f"{SSB}:RBOFfset {SSB_RB_OFFSET}",
        f"{SSB}:SCOFfset 0",
        f"{SSB}:STATe ON",
        f"{SSB}:CCODing:STATe ON",
        f"{SSB}:MIB:STATe OFF",
        f"{SSB}:MIB:SCSC {MIB_COMMON_SCS}",
        f"{SSB}:MIB:ASOF:STATe ON",
        f"{SSB}:MIB:CSZero {CORESET_ZERO}",
        f"{SSB}:MIB:SSZero 4",
        f"{SSB}:MIB:CBARred NBAR",
        f"{NR}:UBWP:NUSer 1",
    ])
    if SUBCARRIER_SPACING_KHZ == 30:
        commands.append(f"{BWP}:SCSPacing N30")
    commands.extend([
        f"{BWP}:RBNUMber {CORESET_RBS}",
        f"{BWP}:RBOFfset {BWP_RB_OFFSET}",
        f"{BWP}:PDSCh:DMTA:APINdex 2",
    ])
    occasions = coreset_occasions()
    commands.extend(f"{scheduling_group(subframe)}:NALLoc 0" for subframe in range(20))
    for subframe in sorted({occasion[0] for occasion in occasions}):
        count = sum(occasion[0] == subframe for occasion in occasions)
        commands.append(f"{scheduling_group(subframe)}:NALLoc {count}")
    for subframe, slot, allocation_index in occasions:
        group = scheduling_group(subframe)
        allocation = f"{group}:ALLoc{allocation_index}"
        dci = f"{allocation}:CS:DCI0"
        commands.extend([
            f"{allocation}:CONTent COReset",
            f"{allocation}:SLOT {slot}",
            f"{allocation}:SYMNumber 1",
            f"{allocation}:SYMoffset 0",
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
        f"{NR}:UBWP:USER0:DSCH:DATA PN9",
        f"{NR}:OUTPut:POWer:MODE PSDConst",
        f"{NR}:OUTPut:POWer:RSBW {REFERENCE_BANDWIDTH_HZ}",
        f"SOURce1:POWer:LEVel:IMMediate:AMPLitude {RF_LEVEL_DBM}",
    ])
    # After all CORESET/DCI writes, so a failure isolates the AP-map commands.
    commands.extend(ssb_beam_power_commands())
    return commands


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


def expect_token(instrument: Instrument, command: str, expected: str) -> None:
    actual = instrument.query(command)
    if actual.upper() != expected.upper():
        raise RuntimeError(f"{command} returned {actual!r}, expected {expected!r}.")


def ssb_frequency_offsets(instrument: Instrument) -> tuple[float, float]:
    """Return cell-to-RF and SSB-to-cell offsets, in Hz."""
    cell_offset = float(instrument.query(f"{CELL}:DFReq?"))
    ssb_offset = float(instrument.query(f"{SSB}:DFReq?"))
    if not math.isfinite(cell_offset) or not math.isfinite(ssb_offset):
        raise RuntimeError(f"Invalid frequency offsets: cell {cell_offset}, SSB {ssb_offset}. RF remains off.")
    return cell_offset, ssb_offset


def align_ssb_center(instrument: Instrument) -> None:
    """Tune the RF carrier and cell phase reference with RF and baseband off."""
    cell_offset, ssb_offset = ssb_frequency_offsets(instrument)
    carrier_frequency = SSB_CENTER_FREQUENCY_HZ - ssb_offset
    rf_frequency = carrier_frequency - cell_offset
    if not 0 < carrier_frequency <= 6_000_000_000 or not 0 < rf_frequency <= 6_000_000_000:
        raise ValueError(
            f"SSB center {SSB_CENTER_FREQUENCY_HZ} Hz requires RF {rf_frequency:g} Hz "
            f"and cell carrier {carrier_frequency:g} Hz, outside this script's 0-6 GHz range."
        )
    instrument.write(f"{NR}:NODE:RFPHase:MODE MANual")
    instrument.write(f"{CELL}:PCFReq {carrier_frequency:.6f}")
    instrument.write(f"SOURce1:FREQuency:CW {rf_frequency:.6f}")


def verify_ssb_center(instrument: Instrument) -> None:
    cell_offset, ssb_offset = ssb_frequency_offsets(instrument)
    rf_frequency = float(instrument.query("SOURce1:FREQuency:CW?"))
    actual_center = rf_frequency + cell_offset + ssb_offset
    if not math.isfinite(actual_center) or abs(actual_center - SSB_CENTER_FREQUENCY_HZ) > 1:
        raise RuntimeError(
            f"SSB center is {actual_center:g} Hz, expected {SSB_CENTER_FREQUENCY_HZ} Hz "
            f"(RF {rf_frequency:g}, cell offset {cell_offset:g}, SSB offset {ssb_offset:g}). RF remains off."
        )
    mode = instrument.query(f"{NR}:NODE:RFPHase:MODE?").upper()
    if mode not in {"MAN", "MANUAL"}:
        raise RuntimeError(f"Expected manual RF phase compensation, received {mode}.")
    phase_frequency = float(instrument.query(f"{CELL}:PCFReq?"))
    if not math.isfinite(phase_frequency) or abs(phase_frequency - (rf_frequency + cell_offset)) > 1:
        raise RuntimeError(
            f"Phase-compensation frequency {phase_frequency:g} Hz does not match the cell carrier "
            f"{rf_frequency + cell_offset:g} Hz. RF remains off."
        )
    logging.info("Verified SSB center %.6f Hz; RF %.6f Hz; cell carrier %.6f Hz",
                 actual_center, rf_frequency, phase_frequency)


def verify_carrier_grid(instrument: Instrument) -> None:
    if SUBCARRIER_SPACING_KHZ == 15:
        for command, expected in (
            (f"{CELL}:TXBW:S15K:USE?", 1),
            (f"{CELL}:TXBW:S30K:USE?", 0),
            (f"{CELL}:TXBW:S15K:NRB?", CARRIER_RBS_15KHZ),
            (f"{CELL}:TXBW:POINta?", POINT_A_OFFSET_15KHZ_HZ),
            (f"{CELL}:TXBW:S15K:OFFSet?", 0),
        ):
            instrument.expect_number(command, expected)
        expect_token(instrument, f"{BWP}:SCSPacing?", "N15")


def verify_basic_nr(instrument: Instrument) -> None:
    instrument.expect_number(f"{NR}:STATe?", 1)
    trigger_mode = instrument.query(f"{NR}:TRIGger:SEQuence?").upper()
    if trigger_mode not in {TRIGGER_MODE.upper(), "ARET"}:
        raise RuntimeError(f"Expected {TRIGGER_MODE} trigger mode, received {trigger_mode}.")
    trigger_source = instrument.query(f"{NR}:TRIGger:SOURce?").upper()
    if trigger_source != TRIGGER_SOURCE:
        raise RuntimeError(f"Expected {TRIGGER_SOURCE} trigger source, received {trigger_source}.")
    verify_ssb_center(instrument)
    instrument.expect_number("SOURce1:POWer:LEVel:IMMediate:AMPLitude?", RF_LEVEL_DBM)


def verify_sib1_preparation(instrument: Instrument) -> None:
    verify_basic_nr(instrument)
    instrument.expect_number(f"{NR}:OUTPut:SEQLen?", 2)
    instrument.expect_number(f"{CELL}:CELLid?", CELL_ID)
    expect_token(instrument, f"{CELL}:CBW?", f"BW{CHANNEL_BANDWIDTH_MHZ}")
    verify_carrier_grid(instrument)
    instrument.expect_number(f"{CELL}:TAPos?", 2)


def verify_configuration(instrument: Instrument) -> None:
    if SSB_LENGTH == 8:
        deployment = instrument.query(f"{CELL}:CARDeply?").upper()
        if deployment not in {"FR1GT3", "BT36", "BT37125"}:
            raise RuntimeError(f"L8 SSB pattern requires above-3-GHz deployment, received {deployment}.")
    for command, expected in (
        (f"{CELL}:CBW?", f"BW{CHANNEL_BANDWIDTH_MHZ}"),
        (f"{SSB}:SCSPacing?", f"N{SUBCARRIER_SPACING_KHZ}"),
        (f"{BWP}:SCSPacing?", f"N{SUBCARRIER_SPACING_KHZ}"),
        (f"{SSB}:MIB:SCSC?", MIB_COMMON_SCS),
        (f"{SSB}:CASE?", SSB_CASE),
        (f"{SSB}:L?", f"L{SSB_LENGTH}"),
    ):
        expect_token(instrument, command, expected)
    verify_carrier_grid(instrument)
    pattern, width = next(csv.reader([instrument.query(f"{SSB}:POSition:PATTern?")]))
    pattern = pattern.strip().upper()
    base = {"#H": 16, "#B": 2}.get(pattern[:2])
    if base is None or int(width) != SSB_LENGTH or int(pattern[2:], base) != int(SSB_POSITIONS, 2):
        raise RuntimeError(f"Expected SSB mask {SSB_POSITIONS}, received {pattern},{width}.")
    for beam in SSB_INDICES if SSB_POWER_STEP_ACTIVE else ():
        mapping = f"{SSB}:POSition:APMap{beam}:COL0:ROW0"
        instrument.expect_number(f"{mapping}:REAL?", ssb_beam_amplitude(beam))
        instrument.expect_number(f"{mapping}:IMAGinary?", 0)
    instrument.expect_number(f"{NR}:OUTPut:SEQLen?", 2)
    instrument.expect_number(f"{CELL}:CELLid?", CELL_ID)
    periodicity = instrument.query(f"{SSB}:BSPeriodicty?")
    if periodicity.upper() != f"BS{SSB_BURST_PERIOD_MS}":
        raise RuntimeError(f"Expected a {SSB_BURST_PERIOD_MS} ms SSB burst period, received {periodicity}.")
    instrument.expect_number(f"{BWP}:RBNumber?", CORESET_RBS)
    instrument.expect_number(f"{BWP}:RBOFfset?", BWP_RB_OFFSET)
    instrument.expect_number(f"{SSB}:RBOFfset?", SSB_RB_OFFSET)
    instrument.expect_number(f"{SSB}:SCOFfset?", 0)
    instrument.expect_number(f"{SSB}:MIB:CSZero?", CORESET_ZERO)
    instrument.expect_number(f"{SSB}:MIB:SSZero?", 4)
    instrument.expect_number(f"{SSB}:MIB:SFOFfset?", 0)
    instrument.expect_number(f"{NR}:OUTPut:POWer:RSBW?", REFERENCE_BANDWIDTH_HZ)
    occasions = coreset_occasions()
    for subframe, slot, allocation_index in occasions:
        coreset = f"{scheduling_group(subframe)}:ALLoc{allocation_index}"
        content = instrument.query(f"{coreset}:CONTent?")
        if content.upper() not in {"COR", "CORESET"}:
            raise RuntimeError(f"Subframe {subframe}: expected CORESET, received {content}.")
        for field, expected in (
            ("SLOT", slot), ("SYMoffset", 0), ("SYMNumber", 1),
            ("RBOFfset", 0), ("RBNumber", CORESET_RBS), ("STATe", 1),
            ("CS:ID", 0), ("CS:NDCI", 1), ("CS:DCI0:RNTI", 65535),
            ("CS:DCI0:CPDSch", 1),
        ):
            instrument.expect_number(f"{coreset}:{field}?", expected)
    for subframe in sorted({occasion[0] for occasion in occasions}):
        expected_slots = sorted(occasion[1] for occasion in occasions if occasion[0] == subframe)
        group = f"{scheduling_group(subframe)}:RESulting"
        count = int(instrument.query(f"{group}:NALLoc?"))
        if not 1 <= count <= 100:
            raise RuntimeError(f"Unexpected resulting allocation count: {count}.")
        pdsch_slots = []
        for allocation_index in range(count):
            allocation = f"{group}:ALLoc{allocation_index}"
            if instrument.query(f"{allocation}:CONTent?").upper() not in {"PDS", "PDSC", "PDSCH"}:
                continue
            pdsch_slots.append(int(instrument.query(f"{allocation}:SLOT?")))
            for field, expected in (
                ("RBOFfset", 0), ("RBNumber", 10),
                ("SYMoffset", 2), ("SYMNumber", 12), ("CW0:PHYSbits", 2160),
            ):
                instrument.expect_number(f"{allocation}:{field}?", expected)
            check_transport_block(instrument.query(f"{allocation}:INFO?"))
        if sorted(pdsch_slots) != expected_slots:
            raise RuntimeError(f"Subframe {subframe}: expected PDSCH slots {expected_slots}, found {pdsch_slots}.")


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


def dialog_names(dialog_ids: str) -> list[str]:
    """Drop the position/size parts ($x, $y, $h, $w) from DISPlay:DIALog:ID? entries."""
    return [re.sub(r"\$[xyhw]-?\d+", "", entry) for entry in dialog_ids.split()]


def reopen_dialogs(instrument: Instrument, dialogs: list[str]) -> None:
    for dialog in dialogs:
        try:
            instrument.write(f"DISPlay:DIALog:OPEN '{dialog}'")
        except RuntimeError:
            logging.exception("Could not reopen dialog %s", dialog)
            print(f"WARNING: Could not reopen dialog {dialog}.", file=sys.stderr)


def connect(ip: str) -> RsSmw:
    resource = f"TCPIP::{ip}::{SCPI_PORT}::SOCKET"
    driver = RsSmw(resource, id_query=True, reset=False, options="SelectVisa='socket'")
    driver.utilities.visa_timeout = TIMEOUT_MS
    driver.utilities.opc_timeout = TIMEOUT_MS
    return driver


def restart_firmware(ip: str) -> None:
    """Restart the SMW firmware, then wait until its startup is complete."""
    logging.info("WRITE SYSTem:RESTart")
    with socket.create_connection((ip, SCPI_PORT), timeout=10) as connection:
        connection.sendall(b"SYSTem:RESTart\n")
        # The firmware closes this session when it shuts down.
        connection.settimeout(120)
        try:
            while connection.recv(4096):
                pass
        except TimeoutError as error:
            raise RuntimeError("SMW200A did not start the firmware restart.") from error
        except OSError:
            pass
    deadline = time.monotonic() + RESTART_TIMEOUT_S
    while time.monotonic() < deadline:
        time.sleep(5)
        try:
            with socket.create_connection((ip, SCPI_PORT), timeout=5) as connection:
                connection.settimeout(10)
                connection.sendall(b"SYSTem:STARtup:COMPlete?\n")
                if connection.recv(64).strip() == b"1":
                    logging.info("Firmware restart complete")
                    return
        except OSError:
            continue
    raise RuntimeError(f"SMW200A did not finish restarting within {RESTART_TIMEOUT_S} s.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ip", default=SMW_IP, help="SMW200A IPv4 address")
    parser.add_argument("--stage", type=int, choices=(0, 1, 2, 3), default=CONFIGURATION_STAGE,
                        help="0: basic NR; 1: prerequisites; 2: PN9 PDSCH; 3: stored SIB1")
    parser.add_argument("--data-list", default=SIB1_DATA_LIST, help="Instrument-local SIB1 .dm_iqd path for stage 3")
    parser.add_argument("--dry-run", action="store_true", help="Print SCPI; do not connect")
    parser.add_argument("--rf-on", action="store_true", help="Compatibility option; RF is now enabled by default")
    args = parser.parse_args()
    ipaddress.IPv4Address(args.ip)
    if args.stage >= 2:
        commands = configuration_commands()
    elif args.stage == 1:
        commands = sib1_preparation_commands()
    else:
        commands = basic_nr_commands()
    print(f"Requested SSB center: {SSB_CENTER_FREQUENCY_HZ / 1_000_000:.6f} MHz.")
    if args.stage >= 1:
        print(f"Selected profile: {SUBCARRIER_SPACING_KHZ} kHz SCS, "
              f"{CHANNEL_BANDWIDTH_MHZ} MHz bandwidth.")
    if args.stage >= 2 and SUBCARRIER_SPACING_KHZ == 15:
        print(f"Custom lab waveform: Case A/L{SSB_LENGTH}, not a band-specific n77/n78 profile.")
        print("The stored n25 SIB1 is unchanged: it advertises offsetToPointA=18, "
              f"whereas this centered waveform requires {SSB_RB_OFFSET}.")
    if args.dry_run:
        if CLOSE_DIALOGS_WHILE_CONFIGURING:
            print("Record DISPlay:DIALog:ID?, then DISPlay:DIALog:CLOSe:ALL; reopen those dialogs after RF ON.")
        if RESTART_IF_L8_LOADED:
            print(f"If {SSB}:L? returns L8: OUTPut1:STATe OFF, SYSTem:RESTart, wait for startup.")
        print("\n".join(commands))
        if args.stage == 3:
            print(f"Read {args.data_list}; reuse {PADDED_SIB1_DATA_LIST} or create it if absent when padding is needed.")
        print(f"With RF and baseband OFF, query {CELL}:DFReq? (cell_offset_hz) "
              f"and {SSB}:DFReq? (ssb_offset_hz).")
        print(f"{NR}:NODE:RFPHase:MODE MANual")
        print(f"Set {CELL}:PCFReq to {SSB_CENTER_FREQUENCY_HZ} - ssb_offset_hz.")
        print(f"Set SOURce1:FREQuency:CW to {SSB_CENTER_FREQUENCY_HZ} - ssb_offset_hz - cell_offset_hz.")
        print("Exact carrier frequencies require instrument readback; dry-run does not guess preset offsets.")
        print(f"{NR}:STATe ON")
        print("Verify RF + cell_offset_hz + ssb_offset_hz equals the requested SSB center "
              "within 1 Hz, and phase compensation matches the cell carrier, before RF ON.")
        print("SOURce1:IQ:STATe ON")
        print("OUTPut1:STATe ON")
        print("Verify I/Q modulation and RF state are both ON.")
        print(f"Stage {args.stage}.")
        if args.stage >= 2:
            payload_description = "stored SIB1 list" if args.stage == 3 else "PN9 data, not SIB1"
            print(f"PDCCH/CORESET0 and PDSCH enabled in slots {CORESET_SLOTS}; {payload_description}.")
            print(f"PCI {CELL_ID}; SSB Case {SSB_CASE}, L{SSB_LENGTH}; SSB indices {SSB_INDICES}; "
                  f"SSB burst period {SSB_BURST_PERIOD_MS} ms.")
            if SSB_POWER_STEP_ACTIVE:
                print("SSB relative power by index: " + ", ".join(
                    f"{beam}: {-beam * SSB_POWER_STEP_DB:g} dB" for beam in SSB_INDICES
                ))
            else:
                print("SSB power step disabled; all SSB indices use the same power.")
        else:
            print("Custom MIB and CORESET/DCI scheduling remain disabled.")
        if args.stage >= 2 and SSB_LENGTH == 8:
            print("L8 SSB pattern selects FR1GT3 deployment before configuring L8.")
        else:
            print("Deployment changes remain disabled.")
        print("RF and Mod after verification: ON")
        return 0

    if not -145 <= RF_LEVEL_DBM <= 0:
        raise ValueError("This script limits RF_LEVEL_DBM to -145 through 0 dBm.")
    logging.basicConfig(
        filename=LOG_FILE, level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s", force=True,
    )
    print(f"Connecting to {args.ip}. This replaces the NR5G configuration on path A.")
    driver = connect(args.ip)
    instrument = Instrument(driver)
    changed = False
    successful = False
    try:
        identity = driver.utilities.idn_string
        print(identity)
        check_firmware(identity)
        options = instrument.query("*OPT?")
        if not re.search(r"\b(?:SMW-)?K144\b", options, re.IGNORECASE):
            raise RuntimeError("The instrument does not report the required SMW-K144 option.")
        open_dialogs = []
        if CLOSE_DIALOGS_WHILE_CONFIGURING:
            open_dialogs = dialog_names(instrument.query("DISPlay:DIALog:ID?"))
            if open_dialogs:
                print("Closing open dialogs while configuring: " + ", ".join(open_dialogs))
                instrument.write("DISPlay:DIALog:CLOSe:ALL")
        if RESTART_IF_L8_LOADED and instrument.query(f"{SSB}:L?").upper() == "L8":
            print("An L8 SS/PBCH setup is loaded; restarting the SMW200A firmware first...")
            instrument.write("OUTPut1:STATe OFF")
            driver.close()
            driver = None
            restart_firmware(args.ip)
            driver = connect(args.ip)
            instrument = Instrument(driver)
            print(f"Restart complete: {driver.utilities.idn_string}")
        bits = read_payload(instrument, args.data_list) if args.stage == 3 else ""
        if bits:
            print(f"SIB1 list: {len(bits)} bits + {TRANSPORT_BLOCK_BITS - len(bits)} zero-padding bits.")
        changed = True
        for command in commands:
            instrument.write(command)
        selected_list = prepare_payload(instrument, args.data_list, bits) if args.stage == 3 else None
        align_ssb_center(instrument)
        instrument.write(f"{NR}:STATe ON")
        if args.stage >= 2:
            verify_basic_nr(instrument)
            verify_configuration(instrument)
        elif args.stage == 1:
            verify_sib1_preparation(instrument)
        else:
            verify_basic_nr(instrument)
        instrument.write("SOURce1:IQ:STATe ON")
        instrument.write("OUTPut1:STATe ON")
        instrument.expect_number("SOURce1:IQ:STATe?", 1)
        instrument.expect_number("OUTPut1:STATe?", 1)
        successful = True
        if open_dialogs:
            reopen_dialogs(instrument, open_dialogs)
            print("Reopened dialogs: " + ", ".join(open_dialogs))
        print(f"Stage {args.stage} configuration verified. RF ON, Mod ON.")
        print(f"Verified SSB center: {SSB_CENTER_FREQUENCY_HZ / 1_000_000:.6f} MHz.")
        if args.stage >= 2:
            print(f"SSB Case {SSB_CASE}; SSB indices {SSB_INDICES}; PDCCH/PDSCH slots {CORESET_SLOTS}, "
                  "repeating every 20 ms.")
            if SSB_POWER_STEP_ACTIVE:
                print(f"SSB beam power step: {-SSB_POWER_STEP_DB:g} dB per index.")
        if selected_list:
            print(f"SIB1 data source: {selected_list}; original file unchanged.")
        else:
            print("SIB1 data-list transmission not enabled.")
        print(f"Command/readback log: {LOG_FILE}")
        return 0
    finally:
        if driver is not None and changed and not successful:
            for command in ("OUTPut1:STATe OFF", "SOURce1:IQ:STATe OFF"):
                try:
                    instrument.write(command)
                except Exception:
                    logging.exception("Could not disable output; check the instrument locally.")
                    print("WARNING: Could not confirm output off. Check the instrument locally.", file=sys.stderr)
        if driver is not None:
            driver.close()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        logging.exception("NR configuration failed")
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)
