"""Configure an SMW200A FR2 (n258, 100 MHz) downlink waveform that carries a supplied SIB1.

Set SSB_SCS_KHZ and SSB_BEAMS below, or override them with --scs and --beams
for one run. PDCCH and PDSCH stay at 120 kHz. One beam transmits a single SSB
position (--beam-index, default 0); N beams (2-64) transmit SSB indices
0 to N-1. Beam powers descend by BEAM_POWER_STEP_DB per beam in groups of
BEAM_POWER_GROUP_SIZE: indices 0, 10, 20, ... are at maximum power. SIB1
(PDCCH + PDSCH) is scheduled only for the first active SSB index. Set
ENABLE_DUMMY_RES to fill unallocated resource elements with 120 kHz PN9/QPSK
dummy data.

The SIB1 payload is uploaded unchanged (129 bytes, 1,032 bits) and is not
re-encoded; its ASN.1 fields do not follow this waveform. I/Q modulation and RF
are turned on automatically once every readback check passes.
"""

import argparse
import csv
import hashlib
import ipaddress
import logging
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from RsSmw import RsSmw

SSB_SCS_KHZ = 240  # 120 for Case D or 240 for Case E.
SSB_BEAMS = 10      # Active SSB positions, 1-64 (indices 0 to N-1); SIB1 only for the first.
BEAM_POWER_STEP_DB = 0.1  # Each SSB beam is this many dB weaker than the previous one; 0 = equal power.
BEAM_POWER_GROUP_SIZE = 64  # The ramp restarts every N beams: indices 0, N, 2N, ... at max power.
ENABLE_DUMMY_RES = False  # True fills unallocated REs with 120 kHz PN9/QPSK at 0 dB; False leaves them empty.

SIB1_HEX = (
    "6C80140209884980D19C007060F464601214104304203020021212020080000C82C8BA6EBF02BF04"
    "0C000C000020106E1006000020107E18180018000040200010C2A700A201B403580861935000620000"
    "641D5C8BA6E54AF0000D14F7FC5D8993B44B7898B1ADE3DBC8B7976F32DD455C0A81C3C3FFD0C4074"
    "012706F62180000"
)
SIB1_BYTES = bytes.fromhex(SIB1_HEX)
BITS = "".join(f"{byte:08b}" for byte in SIB1_BYTES)
DATA_LIST = f"/var/user/sib1_fr2_{hashlib.sha256(SIB1_BYTES).hexdigest()[:12]}.dm_iqd"

SMW_IP = "172.16.41.119"
SCPI_PORT = 5025
TIMEOUT_MS = 180_000
DEFAULT_SSB_CENTER_MHZ = 25010.4
# 100 MHz carrier must stay inside n258 (24.25-27.5 GHz).
BAND_LOW_HZ, BAND_HIGH_HZ = 24_250_000_000, 27_500_000_000
CHANNEL_BANDWIDTH_HZ = 100_000_000
RF_LEVEL_DBM = -60.0
CELL_ID = 400
SSB_COUNT = 64
SSB_BURST_PERIOD_MS = 20
SSB_HALF_FRAME = 3
SSB_RB_OFFSET = 4      # SSB offset to Point A, in 60 kHz RBs
BWP_RB_OFFSET = 2      # same position in 120 kHz RBs
CARRIER_RBS = 66
POINT_A_OFFSET_HZ = -(CARRIER_RBS * 12 * 120_000) // 2
SLOTS_PER_SUBFRAME = 8  # 120 kHz PDCCH/PDSCH
FIRST_MONITORING_SLOT = 20  # Search Space Zero 2: O=2.5 ms, M=1 -> slots n0 and n0+1
SEARCH_SPACE_ZERO = 2
CORESET_ZERO = 0
PDSCH_RBS = 8
PDSCH_SYMBOL_OFFSET, PDSCH_SYMBOLS = 2, 12
PDSCH_PHYSICAL_BITS = PDSCH_RBS * 108 * 2  # QPSK, 108 data REs per RB
MCS = 8
TRANSPORT_BLOCK_BITS = len(BITS)
LOG_FILE_TEMPLATE = "smw_sib1_fr2_{scs}kHz.log"

NR = "SOURce1:BB:NR5G"
CELL = f"{NR}:NODE:CELL0"
SSB = f"{CELL}:SSPBch0"
BWP = f"{NR}:UBWP:USER0:CELL0:DL:BWP0"
TRIGGER_MODE = "ARETrigger"
TRIGGER_SOURCE = "EGT1"


@dataclass(frozen=True)
class Profile:
    scs: int
    beams: int
    beam_index: int | None = None

    def __post_init__(self) -> None:
        if self.scs not in (120, 240):
            raise ValueError("SSB spacing must be 120 or 240 kHz.")
        if not 1 <= self.beams <= SSB_COUNT:
            raise ValueError(f"Beams must be 1-{SSB_COUNT}, received {self.beams}.")
        if self.beams > 1 and self.beam_index is not None:
            raise ValueError("--beam-index applies only with one beam.")
        if self.beam_index is not None and not 0 <= self.beam_index < SSB_COUNT:
            raise ValueError("Beam index must be 0-63.")

    @property
    def case(self) -> str:
        return "D" if self.scs == 120 else "E"

    @property
    def indices(self) -> tuple[int, ...]:
        if self.beams > 1:
            return tuple(range(self.beams))
        return (self.beam_index or 0,)

    @property
    def sib1_index(self) -> int:
        """SSB index whose Type0-PDCCH occasions carry SIB1: the first active one."""
        return self.indices[0]

    @property
    def mask(self) -> str:
        return "".join("1" if i in self.indices else "0" for i in range(SSB_COUNT))

    # TS 38.213 tables 13-8/13-10 (CORESET Zero 0): 120 kHz SSB 24 RB x 2, 240 kHz SSB 48 RB x 1.
    @property
    def coreset_rbs(self) -> int:
        return 24 if self.scs == 120 else 48

    @property
    def coreset_symbols(self) -> int:
        return 2 if self.scs == 120 else 1

    @property
    def slots(self) -> tuple[int, ...]:
        """Monitoring slots n0 and n0 + 1 of the SIB1 SSB index, counted over the 20 ms sequence."""
        return (FIRST_MONITORING_SLOT + self.sib1_index, FIRST_MONITORING_SLOT + self.sib1_index + 1)

    @property
    def frequency_resource(self) -> int:
        # RIV for an 8-RB allocation at BWP RB 0.
        return self.coreset_rbs * (PDSCH_RBS - 1)

    @property
    def reference_bandwidth_hz(self) -> int:
        return self.coreset_rbs * 12 * 120_000

    @property
    def description(self) -> str:
        return (f"{self.scs} kHz Case {self.case}/L{SSB_COUNT}, {len(self.indices)} active position(s), "
                f"SIB1 on SSB index {self.sib1_index}")


def scheduling_group(subframe: int) -> str:
    return f"{NR}:SCHed:CELL0:SUBF{subframe}:USER0:BWPart0"


def occasions(profile: Profile) -> list[tuple[int, int, int]]:
    """(subframe, slot, allocation index) for each CORESET0 occasion."""
    result, counts = [], {}
    for frame_slot in profile.slots:
        subframe, slot = divmod(frame_slot, SLOTS_PER_SUBFRAME)
        result.append((subframe, slot, counts.get(subframe, 0)))
        counts[subframe] = counts.get(subframe, 0) + 1
    return result


def beam_powers_db(profile: Profile) -> dict[int, float]:
    """Relative SSB power per active index: 0 dB at the start of each group, then BEAM_POWER_STEP_DB lower per beam."""
    return {index: round(-BEAM_POWER_STEP_DB * (rank % BEAM_POWER_GROUP_SIZE), 6) + 0.0
            for rank, index in enumerate(profile.indices)}


def beam_power_commands(profile: Profile) -> list[str]:
    # Each SSB position has its own AP 4000 -> baseband output weight; its magnitude sets that beam's amplitude.
    commands = [f"{NR}:MAPCoord CARTesian"]
    for index, power_db in beam_powers_db(profile).items():
        commands.append(f"{SSB}:POSition:APMap{index}:COL0:ROW0:REAL {10 ** (power_db / 20):.6g}")
    return commands


def dummy_re_commands() -> list[str]:
    if not ENABLE_DUMMY_RES:
        return [f"{CELL}:DUMRes:STATe OFF"]
    return [
        f"{CELL}:DUMRes:STATe ON",
        # Match the only carrier numerology in use; unused CORESET0 CCEs stay empty.
        f"{CELL}:DUMRes:SCSPacing N120",
        f"{CELL}:DUMRes:DATA PN9",
        f"{CELL}:DUMRes:MODulation QPSK",
        f"{CELL}:DUMRes:POWer 0",
    ]


def configuration_commands(profile: Profile) -> list[str]:
    commands = [
        "OUTPut1:STATe OFF",
        "SOURce1:IQ:STATe OFF",
        f"{NR}:STATe OFF",
        f"{NR}:PRESet",
        f"{NR}:LINK DOWN",
        f"{CELL}:CARDeply FR2",
        f"{NR}:TRIGger:SOURce {TRIGGER_SOURCE}",
        f"{NR}:TRIGger:SEQuence {TRIGGER_MODE}",
        f"{NR}:OUTPut:SEQLen 2",
        f"{NR}:SCHeduling:MODE AUTO",
        f"{NR}:SCHeduling:RSSPace OFF",
        f"{CELL}:CELLid {CELL_ID}",
        f"{CELL}:CBW BW100",
        f"{CELL}:TAPos 2",
        f"{NR}:UBWP:NUSer 1",
        f"{CELL}:TXBW:S120K:USE ON",
        f"{BWP}:SCSPacing N120",
        f"{CELL}:OFFSet POINta",
        f"{CELL}:TXBW:POINta {POINT_A_OFFSET_HZ}",
        f"{CELL}:TXBW:S120K:OFFSet 0",
        f"{SSB}:SCSPacing N{profile.scs}",
        f"{SSB}:CASE {profile.case}",
        f"{SSB}:L L{SSB_COUNT}",
        f"{SSB}:POSition:PATTern #B{profile.mask},{SSB_COUNT}",
        f"{SSB}:BSPeriodicty BS{SSB_BURST_PERIOD_MS}",
        f"{SSB}:HFRMidx {SSB_HALF_FRAME}",
        f"{SSB}:RBOFfset {SSB_RB_OFFSET}",
        f"{SSB}:SCOFfset 0",
        f"{SSB}:STATe ON",
        f"{SSB}:CCODing:STATe ON",
        f"{SSB}:MIB:STATe OFF",
        f"{SSB}:MIB:SCSC N30_120",
        f"{SSB}:MIB:ASOF:STATe ON",
        f"{SSB}:MIB:CSZero {CORESET_ZERO}",
        f"{SSB}:MIB:SSZero {SEARCH_SPACE_ZERO}",
        f"{SSB}:MIB:CBARred NBAR",
        *beam_power_commands(profile),
        f"{CELL}:TXBW:S60K:USE OFF",
        *dummy_re_commands(),
        f"{BWP}:RBNUMber {profile.coreset_rbs}",
        f"{BWP}:RBOFfset {BWP_RB_OFFSET}",
        f"{BWP}:PDSCh:DMTA:APINdex 2",
        f"{NR}:UBWP:USER0:UEID 65535",
        f"{NR}:UBWP:USER0:DSCH:CCODing:STATe ON",
    ]
    slots = occasions(profile)
    commands.extend(f"{scheduling_group(subframe)}:NALLoc 0" for subframe in range(20))
    for subframe in sorted({s for s, _, _ in slots}):
        commands.append(f"{scheduling_group(subframe)}:NALLoc {sum(s == subframe for s, _, _ in slots)}")
    for subframe, slot, index in slots:
        allocation = f"{scheduling_group(subframe)}:ALLoc{index}"
        dci = f"{allocation}:CS:DCI0"
        commands.extend([
            f"{allocation}:CONTent COReset",
            f"{allocation}:SLOT {slot}",
            f"{allocation}:SYMNumber {profile.coreset_symbols}",
            f"{allocation}:SYMoffset 0",
            f"{allocation}:RBNumber {profile.coreset_rbs}",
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
            f"{dci}:FRDRes {profile.frequency_resource}",
            f"{dci}:TIDRes 0",
            f"{dci}:VTPRb OFF",
            f"{dci}:TB1:MCS {MCS}",
            f"{dci}:TB1:RV 0",
            f"{dci}:SIINd OFF",
            f"{dci}:CPDSch ON",
        ])
    commands.extend([
        f"{NR}:UBWP:USER0:DSCH:DATA PN9",
        f"{NR}:OUTPut:POWer:MODE PSDConst",
        f"{NR}:OUTPut:POWer:RSBW {profile.reference_bandwidth_hz}",
        f"SOURce1:POWer:LEVel:IMMediate:AMPLitude {RF_LEVEL_DBM}",
    ])
    return commands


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


def read_payload(instrument: Instrument, path: str) -> str:
    """Read a native R&S data list and return its bit string."""
    if not path.lower().endswith(".dm_iqd") or any(c in path for c in ("\r", "\n", "://", "\x00")):
        raise ValueError("Use an instrument-local .dm_iqd path, not an FTP URL.")
    escaped = path.replace("'", "''")
    data = instrument.driver.utilities.query_bin_block(f"MMEMory:DATA? '{escaped}'")
    length = re.search(rb"\{DATA BITLENGTH:(\d+)\}", data)
    record = re.search(rb"\{DATA LIST-(\d+):#", data)
    if not data.startswith(b"{TYPE:SMU-DL}") or length is None or record is None:
        raise ValueError("Unsupported R&S data-list format; the file was not modified.")
    bit_count = int(length.group(1))
    byte_count = (bit_count + 7) // 8
    stored = int(record.group(1)) - 1
    # The firmware may pad the data to a 16- or 32-bit boundary.
    if stored not in {byte_count, -(-byte_count // 2) * 2, -(-byte_count // 4) * 4}:
        raise ValueError("Native data-list record length does not match its bit length.")
    start = record.end()
    packed = data[start:start + stored]
    if len(packed) != stored or data[start + stored:start + stored + 1] != b"}":
        raise ValueError("Native data-list data is incomplete.")
    return "".join(f"{byte:08b}" for byte in packed)[:bit_count]


def prepare_sib1(instrument: Instrument, path: str = DATA_LIST) -> None:
    """Create the content-named list if absent, verify every bit, and select it."""
    catalog = next(csv.reader([instrument.query("MMEMory:CATalog? '/var/user'")]))
    if len(catalog) < 2:
        raise RuntimeError("Cannot determine whether the SIB1 data list exists.")
    names = {next(csv.reader([entry]))[0] for entry in catalog[2:] if entry}
    if path in names or Path(path).name in names:
        if read_payload(instrument, path) != BITS:
            raise RuntimeError(f"Existing list {path} differs from the supplied SIB1; not overwritten.")
    else:
        instrument.write(f"SOURce1:BB:DM:DLISt:SELect '{path}'")
        instrument.write("SOURce1:BB:DM:DLISt:DATA " + ",".join(BITS))
        instrument.write(f"SOURce1:BB:DM:DLISt:POINts {TRANSPORT_BLOCK_BITS}")
        if read_payload(instrument, path) != BITS:
            raise RuntimeError(f"Uploaded list {path} differs from the supplied SIB1.")
    select_payload(instrument, path)


def select_payload(instrument: Instrument, path: str) -> None:
    escaped = path.replace("'", "''")
    instrument.write(f"{NR}:STATe OFF")
    instrument.write(f"SOURce1:BB:DM:DLISt:SELect '{escaped}'")
    instrument.expect_number("SOURce1:BB:DM:DLISt:POINts?", TRANSPORT_BLOCK_BITS)
    instrument.write(f"{NR}:UBWP:USER0:DSCH:DATA DLISt")
    instrument.write(f"{NR}:UBWP:USER0:DSCH:DLISt '{escaped.removesuffix('.dm_iqd')}'")
    if instrument.query(f"{NR}:UBWP:USER0:DSCH:DATA?").upper() not in {"DLIS", "DLIST"}:
        raise RuntimeError("PDSCH data source is not the data list.")
    selected = instrument.query(f"{NR}:UBWP:USER0:DSCH:DLISt?").strip("'\"")
    if selected.removesuffix(".dm_iqd") != path.removesuffix(".dm_iqd"):
        raise RuntimeError(f"Data-list name was not retained: {selected!r}, expected {path!r}.")


def ssb_frequency_offsets(instrument: Instrument) -> tuple[float, float]:
    """Return cell-to-RF and SSB-to-cell offsets in Hz."""
    cell_offset = float(instrument.query(f"{CELL}:DFReq?"))
    ssb_offset = float(instrument.query(f"{SSB}:DFReq?"))
    if not math.isfinite(cell_offset) or not math.isfinite(ssb_offset):
        raise RuntimeError("Invalid frequency offsets; RF remains off.")
    return cell_offset, ssb_offset


def align_ssb_center(instrument: Instrument, ssb_center_hz: int) -> None:
    """Tune RF and the phase reference so the SSB center lands on ssb_center_hz."""
    cell_offset, ssb_offset = ssb_frequency_offsets(instrument)
    carrier = ssb_center_hz - ssb_offset
    rf = carrier - cell_offset
    if not (BAND_LOW_HZ + CHANNEL_BANDWIDTH_HZ / 2 <= carrier <= BAND_HIGH_HZ - CHANNEL_BANDWIDTH_HZ / 2):
        raise ValueError(f"The 100 MHz carrier at {carrier:g} Hz does not fit in n258.")
    instrument.write(f"{NR}:NODE:RFPHase:MODE MANual")
    instrument.write(f"{CELL}:PCFReq {carrier:.6f}")
    instrument.write(f"SOURce1:FREQuency:CW {rf:.6f}")


def verify_ssb_center(instrument: Instrument, ssb_center_hz: int) -> None:
    cell_offset, ssb_offset = ssb_frequency_offsets(instrument)
    rf = float(instrument.query("SOURce1:FREQuency:CW?"))
    center = rf + cell_offset + ssb_offset
    if not math.isfinite(center) or abs(center - ssb_center_hz) > 1:
        raise RuntimeError(f"SSB center is {center:g} Hz, expected {ssb_center_hz} Hz. RF remains off.")
    if instrument.query(f"{NR}:NODE:RFPHase:MODE?").upper() not in {"MAN", "MANUAL"}:
        raise RuntimeError("Expected manual RF phase compensation.")
    phase = float(instrument.query(f"{CELL}:PCFReq?"))
    if abs(phase - (rf + cell_offset)) > 1:
        raise RuntimeError(f"Phase-compensation frequency {phase:g} Hz differs from the carrier.")


def transport_block_sizes(info: Any) -> list[int]:
    sizes: list[int] = []

    def key(value: str) -> str:
        return "".join(c for c in value.lower() if c.isalnum())

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            for name, child in value.items():
                if key(name) in {"transportblocksize", "tbs"}:
                    sizes.append(int(child))
                else:
                    visit(child)
            if key(str(value.get("name", value.get("Name", "")))) in {"transportblocksize", "tbs"}:
                sizes.append(int(value.get("value", value.get("Value"))))
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(info)
    return sizes


def check_transport_block(info_text: str) -> None:
    import json
    sizes = transport_block_sizes(json.loads(info_text))
    if sizes != [TRANSPORT_BLOCK_BITS]:
        raise RuntimeError(f"Expected one {TRANSPORT_BLOCK_BITS}-bit transport block, found {sizes}.")


def verify_beam_powers(instrument: Instrument, profile: Profile) -> None:
    if instrument.query(f"{NR}:MAPCoord?").upper() not in {"CART", "CARTESIAN"}:
        raise RuntimeError("Expected Cartesian antenna-port mapping coordinates.")
    instrument.expect_number(f"{SSB}:POWer?", 0)
    for index, expected_db in beam_powers_db(profile).items():
        weight = f"{SSB}:POSition:APMap{index}:COL0:ROW0"
        magnitude = math.hypot(float(instrument.query(f"{weight}:REAL?")),
                               float(instrument.query(f"{weight}:IMAGinary?")))
        actual_db = 20 * math.log10(magnitude) if magnitude > 0 else -math.inf
        if abs(actual_db - expected_db) > 0.01:
            raise RuntimeError(f"SSB index {index} power is {actual_db:.3f} dB, expected {expected_db:g} dB.")


def verify_configuration(instrument: Instrument, profile: Profile, ssb_center_hz: int) -> None:
    # Writing FR2 is read back as FR2_1 (FR2-1) on SMW200A firmware 5.50.
    deployment = instrument.query(f"{CELL}:CARDeply?").upper()
    if deployment not in {"FR2", "FR2_1"}:
        raise RuntimeError(f"Expected FR2 deployment, received {deployment!r}.")
    for command, expected in (
        (f"{CELL}:CBW?", "BW100"),
        (f"{SSB}:SCSPacing?", f"N{profile.scs}"),
        (f"{BWP}:SCSPacing?", "N120"),
        (f"{SSB}:MIB:SCSC?", "N30_120"),
        (f"{SSB}:CASE?", profile.case),
        (f"{SSB}:L?", f"L{SSB_COUNT}"),
        (f"{SSB}:BSPeriodicty?", f"BS{SSB_BURST_PERIOD_MS}"),
        (f"{NR}:TRIGger:SOURce?", TRIGGER_SOURCE),
    ):
        expect_token(instrument, command, expected)
    pattern, width = next(csv.reader([instrument.query(f"{SSB}:POSition:PATTern?")]))
    pattern = pattern.strip().upper()
    base = {"#H": 16, "#B": 2}.get(pattern[:2])
    if base is None or int(width) != SSB_COUNT or int(pattern[2:], base) != int(profile.mask, 2):
        raise RuntimeError(f"Expected SSB mask {profile.mask}, received {pattern},{width}.")
    for command, expected in (
        (f"{NR}:STATe?", 1),
        (f"{NR}:OUTPut:SEQLen?", 2),
        (f"{CELL}:CELLid?", CELL_ID),
        (f"{CELL}:DUMRes:STATe?", int(ENABLE_DUMMY_RES)),
        (f"{CELL}:TXBW:POINta?", POINT_A_OFFSET_HZ),
        (f"{SSB}:HFRMidx?", SSB_HALF_FRAME),
        (f"{SSB}:RBOFfset?", SSB_RB_OFFSET),
        (f"{SSB}:SCOFfset?", 0),
        (f"{SSB}:MIB:CSZero?", CORESET_ZERO),
        (f"{SSB}:MIB:SSZero?", SEARCH_SPACE_ZERO),
        (f"{BWP}:RBNumber?", profile.coreset_rbs),
        (f"{BWP}:RBOFfset?", BWP_RB_OFFSET),
        (f"{NR}:OUTPut:POWer:RSBW?", profile.reference_bandwidth_hz),
        ("SOURce1:POWer:LEVel:IMMediate:AMPLitude?", RF_LEVEL_DBM),
    ):
        instrument.expect_number(command, expected)
    if ENABLE_DUMMY_RES:
        for command, expected in (
            (f"{CELL}:DUMRes:SCSPacing?", "N120"), (f"{CELL}:DUMRes:DATA?", "PN9"),
            (f"{CELL}:DUMRes:MODulation?", "QPSK"),
        ):
            expect_token(instrument, command, expected)
        instrument.expect_number(f"{CELL}:DUMRes:POWer?", 0)
    verify_beam_powers(instrument, profile)
    verify_ssb_center(instrument, ssb_center_hz)
    slots = occasions(profile)
    for subframe, slot, index in slots:
        coreset = f"{scheduling_group(subframe)}:ALLoc{index}"
        if instrument.query(f"{coreset}:CONTent?").upper() not in {"COR", "CORESET"}:
            raise RuntimeError(f"Subframe {subframe}: expected CORESET.")
        for field, expected in (
            ("SLOT", slot), ("SYMoffset", 0), ("SYMNumber", profile.coreset_symbols),
            ("RBOFfset", 0), ("RBNumber", profile.coreset_rbs), ("STATe", 1),
            ("CS:DCI0:RNTI", 65535), ("CS:DCI0:FRDRes", profile.frequency_resource),
            ("CS:DCI0:CPDSch", 1),
        ):
            instrument.expect_number(f"{coreset}:{field}?", expected)
    for subframe in sorted({s for s, _, _ in slots}):
        expected_slots = sorted(slot for s, slot, _ in slots if s == subframe)
        group = f"{scheduling_group(subframe)}:RESulting"
        count = int(instrument.query(f"{group}:NALLoc?"))
        found = []
        for index in range(count):
            allocation = f"{group}:ALLoc{index}"
            if instrument.query(f"{allocation}:CONTent?").upper() not in {"PDS", "PDSC", "PDSCH"}:
                continue
            found.append(int(instrument.query(f"{allocation}:SLOT?")))
            for field, expected in (
                ("RBOFfset", 0), ("RBNumber", PDSCH_RBS), ("SYMoffset", PDSCH_SYMBOL_OFFSET),
                ("SYMNumber", PDSCH_SYMBOLS), ("CW0:PHYSbits", PDSCH_PHYSICAL_BITS),
            ):
                instrument.expect_number(f"{allocation}:{field}?", expected)
            check_transport_block(instrument.query(f"{allocation}:INFO?"))
        if sorted(found) != expected_slots:
            raise RuntimeError(f"Subframe {subframe}: expected PDSCH slots {expected_slots}, found {found}.")


def check_firmware(identity: str) -> None:
    fields = identity.split(",")
    if len(fields) < 4 or "SMW200A" not in fields[1].upper():
        raise RuntimeError(f"Expected an SMW200A, received: {identity}")
    match = re.match(r"\s*(\d+)\.(\d+)\.(\d+)\.(\d+)", fields[3])
    if match is None:
        raise RuntimeError(f"Cannot determine firmware version from: {identity}")
    if tuple(map(int, match.groups())) < (4, 70, 26, 51):
        raise RuntimeError("Firmware >= 4.70.026.51 is required.")


def connect(ip: str) -> RsSmw:
    driver = RsSmw(f"TCPIP::{ip}::{SCPI_PORT}::SOCKET", id_query=True, reset=False,
                   options="SelectVisa='socket'")
    driver.utilities.visa_timeout = TIMEOUT_MS
    driver.utilities.opc_timeout = TIMEOUT_MS
    return driver


def parse_arguments() -> tuple[argparse.Namespace, Profile, int]:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ip", default=SMW_IP, help="SMW200A IPv4 address")
    parser.add_argument("--scs", type=int, choices=(120, 240), default=SSB_SCS_KHZ,
                        help="Override SSB subcarrier spacing in kHz (default: %(default)s)")
    parser.add_argument("--beams", type=int, default=SSB_BEAMS, metavar="N",
                        help="Override active SSB positions, 1-64 (default: %(default)s); SIB1 only for the first")
    parser.add_argument("--beam-index", type=int, help="SSB index 0-63 (with one beam; default 0)")
    parser.add_argument("--ssb-center-mhz", type=float, default=DEFAULT_SSB_CENTER_MHZ,
                        help="SSB center frequency in MHz")
    parser.add_argument("--dry-run", action="store_true", help="print SCPI; do not connect")
    parser.add_argument("--rf-on", action="store_true", help="Compatibility option; RF is now enabled by default")
    args = parser.parse_args()
    try:
        ipaddress.IPv4Address(args.ip)
        profile = Profile(args.scs, args.beams, args.beam_index)
    except ValueError as error:
        parser.error(str(error))
    if not (isinstance(BEAM_POWER_GROUP_SIZE, int) and BEAM_POWER_GROUP_SIZE >= 1):
        parser.error("BEAM_POWER_GROUP_SIZE must be a whole number of beams, at least 1.")
    weakest_db = BEAM_POWER_STEP_DB * (min(BEAM_POWER_GROUP_SIZE, profile.beams) - 1)
    if not (math.isfinite(BEAM_POWER_STEP_DB) and BEAM_POWER_STEP_DB >= 0 and weakest_db <= 60):
        parser.error("BEAM_POWER_STEP_DB must be >= 0, with the weakest beam at most 60 dB down.")
    center_hz = round(args.ssb_center_mhz * 1_000_000)
    # The SSB sits below the carrier center, so the carrier edge limits are checked again on readback.
    low, high = BAND_LOW_HZ + CHANNEL_BANDWIDTH_HZ // 2, BAND_HIGH_HZ - CHANNEL_BANDWIDTH_HZ // 2
    if not low <= center_hz <= high:
        parser.error(f"--ssb-center-mhz must be {low / 1e6:g}-{high / 1e6:g} (n258 with a 100 MHz carrier).")
    return args, profile, center_hz


def main() -> int:
    args, profile, center_hz = parse_arguments()
    commands = configuration_commands(profile)
    print(f"Profile: {profile.description}; PDCCH/PDSCH 120 kHz; SSB center {center_hz / 1e6:.6f} MHz.")
    print(f"SIB1: {len(SIB1_BYTES)} bytes ({TRANSPORT_BLOCK_BITS} bits) from {DATA_LIST}; not re-encoded.")
    print(f"CORESET0 {profile.coreset_rbs} RB x {profile.coreset_symbols} symbol(s); SIB1 in slots "
          f"{profile.slots[0]}-{profile.slots[-1]} for SSB index {profile.sib1_index} only.")
    powers = beam_powers_db(profile)
    strongest = ", ".join(str(index) for index, power in powers.items() if power == 0)
    print(f"SSB beam powers: 0 to {min(powers.values()):g} dB in {BEAM_POWER_STEP_DB:g} dB steps, restarting "
          f"every {BEAM_POWER_GROUP_SIZE} beams (SSB indices {strongest} at 0 dB)."
          if min(powers.values()) < 0
          else f"SSB beam power: {f'all {len(powers)} beams' if len(powers) > 1 else 'one beam'} at 0 dB.")
    print("Dummy REs: ON (120 kHz PN9/QPSK in unallocated REs, 0 dB; unused CORESET0 CCEs empty)."
          if ENABLE_DUMMY_RES else "Dummy REs: OFF (unallocated REs empty).")
    if args.dry_run:
        print("\n".join(commands))
        print(f"Upload/verify/select {DATA_LIST} (129 bytes).")
        print(f"With RF and baseband OFF, query {CELL}:DFReq? and {SSB}:DFReq?; set manual phase "
              f"compensation and RF so that RF + cell offset + SSB offset = {center_hz} Hz.")
        print(f"{NR}:STATe ON, then verify the configuration and resulting PDSCH allocations.")
        print("SOURce1:IQ:STATe ON")
        print("OUTPut1:STATe ON")
        print("Verify I/Q modulation and RF state are both ON.")
        print("RF and Mod after verification: ON")
        return 0

    logging.basicConfig(
        filename=Path(__file__).with_name(LOG_FILE_TEMPLATE.format(scs=profile.scs)), level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s", force=True,
    )
    print(f"Connecting to {args.ip}. This replaces the NR5G configuration on path A.")
    driver = connect(args.ip)
    instrument = Instrument(driver)
    try:
        identity = driver.utilities.idn_string
        print(identity)
        check_firmware(identity)
        if not re.search(r"\b(?:SMW-)?K144\b", instrument.query("*OPT?"), re.IGNORECASE):
            raise RuntimeError("The instrument does not report the required SMW-K144 option.")
        for command in commands:
            instrument.write(command)
        prepare_sib1(instrument)
        align_ssb_center(instrument, center_hz)
        instrument.write(f"{NR}:STATe ON")
        verify_configuration(instrument, profile, center_hz)
        instrument.write("SOURce1:IQ:STATe ON")
        instrument.write("OUTPut1:STATe ON")
        instrument.expect_number("SOURce1:IQ:STATe?", 1)
        instrument.expect_number("OUTPut1:STATe?", 1)
        print("Verified; RF and Mod ON.")
    except BaseException:
        for command in ("OUTPut1:STATe OFF", "SOURce1:IQ:STATe OFF"):
            try:
                instrument.write(command)
            except Exception:
                logging.exception("Cleanup failed: %s", command)
        raise
    finally:
        driver.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
