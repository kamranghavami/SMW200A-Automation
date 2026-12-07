"""Configure a 15 kHz NR waveform (SSref 884.55 MHz, PCI 48) carrying SIB1, SIB2 and SIB4."""

import argparse
import csv
from dataclasses import dataclass
import hashlib
import ipaddress
import json
import logging
import math
from pathlib import Path
import re
import sys
from typing import Any

from RsSmw import RsSmw


SMW_IP = "172.16.41.119"
RF_LEVEL_DBM = -60.0
# Fill unused REs with 15 kHz PN9/QPSK dummy data without changing SSB or SIB allocations.
ENABLE_DUMMY_TRAFFIC = False
# With dummy traffic on, also fill unused CORESET0 CCEs. Off by default, as in R&S's SIB1 guide:
# SIB2/SIB4 (AL4 PDCCH) did not decode when unused CCEs were filled.
# Keep this disabled; enabling it stops the receiver detecting SIB2 and SIB4.
ENABLE_DUMMY_CCES = False
SSB_REFERENCE_HZ = 884_550_000
SUBCARRIER_SPACING_HZ = 15_000
SSB_BURST_PERIOD_MS = 20
CELL_ID = 48
SSB_INDEX = 0
SIB1_HEX = "6ca915a0104c46900d40202828178b6f022020550104c8085340436a0238c94100801a0000066c6d922bfa23704020001100800041069404280a10178b08004c10081464c0000019b8db246a42001317198e7ae3c0014150001014022708637602fa060b9c402aa9ee420a268780800000000000"
SIB2_HEX = "0000c0c8c413443072042be50082c003f000000000000000"
SIB4_HEX = (
    "000a4acae13c140213010095c2868f8c9f7ab2b83516f084104020f95a3e3275eacae13f500213010095c2768f8c"
    "9e785400e8042000000000000000"
)

# Decoded from SIB1: band n5, 10 MHz carrier at 15 kHz, offsetToPointA 13,
# controlResourceSetZero 10 (48 RB x 3 symbols, 12 RB below the SSB) and searchSpaceZero 2
# (slots 2 and 3 of even frames for SSB 0). k_SSB 6 puts Point A at 880.32 MHz, 45 MHz above
# the SIB1 uplink Point A (835.32 MHz), i.e. the n5 duplex spacing.
CHANNEL_BANDWIDTH_MHZ = 10
CARRIER_RBS = 52
SSB_RBS = 20
SSB_RB_OFFSET = 13
SSB_SUBCARRIER_OFFSET = 6
CORESET_ZERO = 10
CORESET_RBS = 48
CORESET_SYMBOLS = 3
CORESET_SSB_OFFSET_RBS = 12
SEARCH_SPACE_ZERO = 2
SEARCH_SPACE_ZERO_SLOT = 2
SSB_CENTER_OFFSET_HZ = (
    SSB_RB_OFFSET * 12 + SSB_SUBCARRIER_OFFSET + SSB_RBS * 6
) * SUBCARRIER_SPACING_HZ
POINT_A_HZ = SSB_REFERENCE_HZ - SSB_CENTER_OFFSET_HZ
RF_FREQUENCY_HZ = POINT_A_HZ + CARRIER_RBS * 6 * SUBCARRIER_SPACING_HZ
POINT_A_OFFSET_HZ = POINT_A_HZ - RF_FREQUENCY_HZ
SSB_DELTA_FREQUENCY_HZ = SSB_REFERENCE_HZ - RF_FREQUENCY_HZ
CORESET_RB_OFFSET = SSB_RB_OFFSET - CORESET_SSB_OFFSET_RBS
# SIB1 initialDownlinkBWP.locationAndBandwidth = 14025 (52 RB, start CRB 0).
INITIAL_DL_BWP_RBS = 52
INITIAL_DL_BWP_RB_OFFSET = 0
REFERENCE_BANDWIDTH_HZ = CORESET_RBS * 12 * SUBCARRIER_SPACING_HZ
SLOTS_PER_FRAME = 10

# TAPos 3 with TIDRes 0 selects default-A row 1 (S=3, L=11), the same allocation as the first
# entry (SLIV 66) of the SIB1 pdsch-TimeDomainAllocationList, so the SMW and a UE agree.
TYPE_A_POSITION = 3
TIME_DOMAIN_ROW = 0
PDSCH_START_SYMBOL = 3
PDSCH_SYMBOLS = 11
# Three DM-RS symbols (additional position 2), each reserving 12 REs per PRB.
DMRS_RES_PER_PRB = 36
MODULATION_ORDER = 2
# SIB1 si-SchedulingInfo lists SI messages 1-5 (SIB2, SIB3, SIB4, SIB5, SIB9), each rf128 with
# si-WindowLength s20. TS 38.331 5.2.2.3.2 starts SI message n's window x = (n - 1) * 20 slots
# after SFN mod 128 = 0: SIB2 in SFN 0-1, SIB4 in SFN 4-5. SIB3, SIB5 and SIB9 are not sent.
# With only SSB 0 transmitted, every Type0A occasion in a window serves beam 0.
SI_PERIODICITY_FRAMES = 128
SI_WINDOW_SLOTS = 20
SIB2_SI_MESSAGE = 1
SIB4_SI_MESSAGE = 3
# Slots within each window; those in its first frame follow SIB1 for any beam.
SI_WINDOW_SLOT_OFFSETS = (7, 8, 12, 13)
# Sequence-based PBCH SFN runs 0 to SEQUENCE_FRAMES - 1. 8 frames (80 subframes, 80 ms) is a
# whole number of SSB periods up to 80 ms and covers the last SI window (slots 0-59).
SEQUENCE_FRAMES = 8
TIMEOUT_MS = 180_000
LOG_FILE = Path(__file__).with_name("smw_sib1_sib2_15khz_884p55.log")
# 5G NR Time Plan dialog name, from DISPlay:DIALog:ID? on firmware 5.50.042.88.
TIME_PLAN_DIALOG = "CNr5gTimeplanDlg"
# The manual lists no remote command for the Time Plan's Subframes field, so it is set on the GUI.
TIME_PLAN_NOTE = (
    f"If it shows fewer than {SEQUENCE_FRAMES * 10} subframes, set Subframes to "
    f"{SEQUENCE_FRAMES * 10} on the instrument (no remote command exists for it)."
)
NR = "SOURce1:BB:NR5G"
CELL = f"{NR}:NODE:CELL0"
SSB = f"{CELL}:SSPBch0"
TRIGGER_MODE = "ARETrigger"
TRIGGER_SOURCE = "EGT1"

# TS 38.214 table 5.1.3.2-1.
TBS_TABLE = (
    24, 32, 40, 48, 56, 64, 72, 80, 88, 96, 104, 112, 120, 128, 136, 144, 152, 160, 168, 176,
    184, 192, 208, 224, 240, 256, 272, 288, 304, 320, 336, 352, 368, 384, 408, 432, 456, 480,
    504, 528, 552, 576, 608, 640, 672, 704, 736, 768, 808, 848, 888, 928, 984, 1032, 1064,
    1128, 1160, 1192, 1224, 1256, 1288, 1320, 1352, 1416, 1480, 1544, 1608, 1672, 1736, 1800,
    1864, 1928, 2024, 2088, 2152, 2216, 2280, 2408, 2472, 2536, 2600, 2664, 2728, 2792, 2856,
    2976, 3104, 3240, 3368, 3496, 3624, 3752, 3824,
)
# TS 38.214 table 5.1.3.1-1, QPSK rows (MCS 0-9), target code rate x 1024.
QPSK_RATES = (120, 157, 193, 251, 308, 379, 449, 526, 602, 679)


def transport_block_size(prbs: int, mcs: int) -> int:
    """TS 38.214 5.1.3.2 for one QPSK layer and the PDSCH symbol layout above."""
    if not 0 <= mcs < len(QPSK_RATES):
        raise ValueError(f"MCS {mcs} is not a QPSK index of table 5.1.3.1-1.")
    resource_elements = prbs * (12 * PDSCH_SYMBOLS - DMRS_RES_PER_PRB)
    information = resource_elements * MODULATION_ORDER * QPSK_RATES[mcs] / 1024
    if information > 3824:
        raise ValueError("Transport blocks above 3824 bits are not supported.")
    step = 2 ** max(3, int(math.log2(information)) - 6)
    quantized = max(24, step * math.floor(information / step))
    return next(size for size in TBS_TABLE if size >= quantized)


def required_prbs(bits: int, mcs: int) -> int:
    """Smallest PRB count whose transport block is exactly `bits` long."""
    for prbs in range(1, CORESET_RBS + 1):
        try:
            size = transport_block_size(prbs, mcs)
        except ValueError:
            break
        if size == bits:
            return prbs
    raise ValueError(f"No PRB count gives a {bits}-bit transport block at MCS {mcs}.")


def resource_indication_value(prbs: int, start: int = 0, bandwidth: int = CORESET_RBS) -> int:
    """TS 38.214 5.1.2.2.2 type-1 allocation, as carried in DCI format 1_0."""
    if prbs - 1 <= bandwidth // 2:
        return bandwidth * (prbs - 1) + start
    return bandwidth * (bandwidth - prbs + 1) + (bandwidth - 1 - start)


def sync_raster_gscn(frequency_hz: int) -> int | None:
    """GSCN below 3 GHz (TS 38.101-1 table 5.4.3.1-1): N x 1200 kHz + M x 50 kHz, M in 1, 3, 5."""
    for m in (1, 3, 5):
        n, remainder = divmod(frequency_hz - m * 50_000, 1_200_000)
        if remainder == 0 and 1 <= n <= 2499:
            return 3 * n + (m - 3) // 2
    return None


@dataclass(frozen=True)
class SiMessage:
    name: str
    user: int
    hex_payload: str
    subframes: tuple[int, ...]
    mcs: int
    search_space: str
    aggregation_level: int
    si_indicator: bool
    bwp_rbs: int
    bwp_rb_offset: int
    si_message: int | None = None

    @property
    def coreset_rb_offset(self) -> int:
        return CORESET_RB_OFFSET - self.bwp_rb_offset

    @property
    def bits(self) -> str:
        return "".join(f"{byte:08b}" for byte in bytes.fromhex(self.hex_payload))

    @property
    def prbs(self) -> int:
        return required_prbs(len(self.bits), self.mcs)

    @property
    def riv(self) -> int:
        # DCI 1_0 in a common search space uses the CORESET0 width, not the BWP width.
        return resource_indication_value(self.prbs)

    @property
    def physical_bits(self) -> int:
        return self.prbs * (12 * PDSCH_SYMBOLS - DMRS_RES_PER_PRB) * MODULATION_ORDER

    @property
    def data_list(self) -> str:
        digest = hashlib.sha256(self.bits.encode()).hexdigest()[:8]
        return f"/var/user/{self.name}_{digest}.dm_iqd"


def monitoring_slots(beam_index: int) -> tuple[int, int]:
    """TS 38.213 table 13-11 index 2: O=2, M=1, mu=0, even SFN."""
    if beam_index not in range(4):
        raise ValueError("SSB case A below 3 GHz supports indices 0 through 3.")
    first = SEARCH_SPACE_ZERO_SLOT + beam_index
    return first, first + 1


def sib1_subframes(beam_index: int) -> tuple[int, ...]:
    """SIB1 in the Type0 occasions of every even frame of the sequence."""
    return tuple(
        frame * SLOTS_PER_FRAME + slot
        for frame in range(0, SEQUENCE_FRAMES, 2)
        for slot in monitoring_slots(beam_index)
    )


def si_window_start(si_message: int) -> int:
    """Slot a = x mod N of frame SFN mod T = floor(x / N), counted from SFN 0, is slot x."""
    return (si_message - 1) * SI_WINDOW_SLOTS


def si_subframes(si_message: int) -> tuple[int, ...]:
    start = si_window_start(si_message)
    return tuple(start + offset for offset in SI_WINDOW_SLOT_OFFSETS)


def si_messages(beam_index: int) -> list[SiMessage]:
    """SIB1 uses the SSB-linked Type0 search space, SIB2/SIB4 the Type0A one in their SI windows."""
    return [
        SiMessage(
            name="SIB1", user=0, hex_payload=SIB1_HEX, subframes=sib1_subframes(beam_index),
            mcs=6, search_space="CSS0", aggregation_level=8, si_indicator=False,
            bwp_rbs=CORESET_RBS, bwp_rb_offset=CORESET_RB_OFFSET,
        ),
        SiMessage(
            name="SIB2", user=1, hex_payload=SIB2_HEX, subframes=si_subframes(SIB2_SI_MESSAGE),
            mcs=7, search_space="CSS0A", aggregation_level=4, si_indicator=True,
            bwp_rbs=INITIAL_DL_BWP_RBS, bwp_rb_offset=INITIAL_DL_BWP_RB_OFFSET,
            si_message=SIB2_SI_MESSAGE,
        ),
        # 480 bits: MCS 3 is the highest QPSK index with an exact transport block (10 PRB).
        SiMessage(
            name="SIB4", user=2, hex_payload=SIB4_HEX, subframes=si_subframes(SIB4_SI_MESSAGE),
            mcs=3, search_space="CSS0A", aggregation_level=4, si_indicator=True,
            bwp_rbs=INITIAL_DL_BWP_RBS, bwp_rb_offset=INITIAL_DL_BWP_RB_OFFSET,
            si_message=SIB4_SI_MESSAGE,
        ),
    ]


def check_schedule(messages: list[SiMessage]) -> None:
    """Each message in its own slots inside the sequence, and each SI message inside its window."""
    owners: dict[int, str] = {}
    for message in messages:
        for subframe in message.subframes:
            if not 0 <= subframe < SLOTS_PER_FRAME * SEQUENCE_FRAMES:
                raise ValueError(f"{message.name} subframe {subframe} lies outside the sequence.")
            if subframe in owners:
                raise ValueError(f"{message.name} and {owners[subframe]} share subframe {subframe}.")
            owners[subframe] = message.name
        if message.si_message is not None:
            start = si_window_start(message.si_message)
            if not all(start <= subframe < start + SI_WINDOW_SLOTS for subframe in message.subframes):
                raise ValueError(f"{message.name} lies outside its SI-message window.")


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


def check_transport_block(info_text: str, message: SiMessage) -> None:
    sizes = transport_block_sizes(json.loads(info_text))
    if sizes != [len(message.bits)]:
        raise RuntimeError(
            f"Expected one {len(message.bits)}-bit {message.name} transport block, found {sizes}. "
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


def read_data_list(instrument: Instrument, path: str) -> str:
    """Read the native R&S list's bit length and packed, MSB-first data."""
    escaped = path.replace("'", "''")
    data = instrument.driver.utilities.query_bin_block(f"MMEMory:DATA? '{escaped}'")
    length = re.search(rb"\{DATA BITLENGTH:(\d+)\}", data)
    record = re.search(rb"\{DATA LIST-(\d+):#", data)
    if not data.startswith(b"{TYPE:SMU-DL}") or length is None or record is None:
        raise ValueError(f"{path} is not a native R&S data list.")
    bit_count = int(length.group(1))
    byte_count = (bit_count + 7) // 8
    stored_bytes = int(record.group(1)) - 1
    if stored_bytes not in {byte_count, ((byte_count + 1) // 2) * 2}:
        raise ValueError("Native data-list record length does not match its bit length.")
    start = record.end()
    packed = data[start:start + stored_bytes]
    if len(packed) != stored_bytes or data[start + stored_bytes:start + stored_bytes + 1] != b"}":
        raise ValueError("Native data-list data is incomplete.")
    bits = "".join(f"{byte:08b}" for byte in packed)[:bit_count]
    logging.info("Read %s: %s bits", path, bit_count)
    return bits


def ensure_data_list(instrument: Instrument, message: SiMessage) -> None:
    """Create the content-named list if it is absent or differs; no other file is touched."""
    path, bits = message.data_list, message.bits
    catalog = next(csv.reader([instrument.query("MMEMory:CATalog? '/var/user'")]))
    if len(catalog) < 2:
        raise RuntimeError(f"Cannot determine whether {path} exists.")
    filenames = {next(csv.reader([entry]))[0] for entry in catalog[2:] if entry}
    if Path(path).name in filenames or path in filenames:
        try:
            if read_data_list(instrument, path) == bits:
                return
        except ValueError:
            logging.warning("%s is not a readable data list.", path)
        logging.warning("%s differs from the %s payload; rewriting it.", path, message.name)
    instrument.write(f"SOURce1:BB:DM:DLISt:SELect '{path}'")
    instrument.write("SOURce1:BB:DM:DLISt:DATA " + ",".join(bits))
    instrument.write(f"SOURce1:BB:DM:DLISt:POINts {len(bits)}")
    if read_data_list(instrument, path) != bits:
        raise RuntimeError(f"Stored {message.name} list {path} does not match the payload.")


def select_data_list(instrument: Instrument, message: SiMessage) -> None:
    """Assign an existing list to the message's user with baseband off."""
    path = message.data_list
    dsch = f"{NR}:UBWP:USER{message.user}:DSCH"
    instrument.write(f"{NR}:STATe OFF")
    instrument.write(f"SOURce1:BB:DM:DLISt:SELect '{path}'")
    instrument.expect_number("SOURce1:BB:DM:DLISt:POINts?", len(message.bits))
    instrument.write(f"{dsch}:DATA DLISt")
    instrument.write(f"{dsch}:DLISt '{path.removesuffix('.dm_iqd')}'")
    source = instrument.query(f"{dsch}:DATA?")
    if source.upper() not in {"DLIS", "DLIST"}:
        raise RuntimeError(f"Expected data-list source, received {source}.")
    selected = instrument.query(f"{dsch}:DLISt?").strip("'\"")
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


def user_bwp(user: int) -> str:
    return f"{NR}:UBWP:USER{user}:CELL0:DL:BWP0"


def scheduling_group(subframe: int, user: int) -> str:
    return f"{NR}:SCHed:CELL0:SUBF{subframe}:USER{user}:BWPart0"


def fill_unused_cces() -> bool:
    return ENABLE_DUMMY_TRAFFIC and ENABLE_DUMMY_CCES


def coreset_commands(message: SiMessage) -> list[str]:
    fill_cces = fill_unused_cces()
    commands: list[str] = []
    for subframe in message.subframes:
        group = scheduling_group(subframe, message.user)
        allocation = f"{group}:ALLoc0"
        dci = f"{allocation}:CS:DCI0"
        commands.extend([
            f"{group}:NALLoc 2",
            f"{allocation}:CONTent COReset",
            f"{allocation}:SLOT 0",
            f"{allocation}:SYMoffset 0",
            f"{allocation}:SYMNumber {CORESET_SYMBOLS}",
            f"{allocation}:RBNumber {CORESET_RBS}",
            f"{allocation}:RBOFfset {message.coreset_rb_offset}",
            f"{allocation}:POWer 0",
            f"{allocation}:REPetitions OFF",
            f"{allocation}:STATe ON",
            f"{allocation}:CS:ID 0",
            f"{allocation}:CS:DCCes:STATe {int(fill_cces)}",
            f"{allocation}:CS:NDCI 1",
            f"{dci}:CPDSch OFF",
            f"{dci}:USAGe SI",
            f"{dci}:RNTI 65535",
            f"{dci}:FMT F10",
            f"{dci}:SSP {message.search_space}",
            f"{dci}:AGGLevel AL{message.aggregation_level}",
            f"{dci}:INDex 0",
            f"{dci}:FRDRes {message.riv}",
            f"{dci}:TIDRes {TIME_DOMAIN_ROW}",
            f"{dci}:VTPRb OFF",
            f"{dci}:TB1:MCS {message.mcs}",
            f"{dci}:TB1:RV 0",
            f"{dci}:SIINd {'ON' if message.si_indicator else 'OFF'}",
        ])
        if fill_cces:
            commands.append(f"{allocation}:CS:DCCes:DATA PN9")
    return commands


def pdsch_commands(message: SiMessage) -> list[str]:
    """Define PDSCH explicitly: firmware 5.50 auto/DCI uses BWP width for Type0A RIVs."""
    commands: list[str] = []
    for subframe in message.subframes:
        allocation = f"{scheduling_group(subframe, message.user)}:ALLoc1"
        pdsch = f"{allocation}:PDSCh"
        commands.extend([
            f"{allocation}:CONTent PDSCh",
            f"{allocation}:SLOT 0",
            f"{allocation}:MAPType A",
            f"{allocation}:SYMNumber {PDSCH_SYMBOLS}",
            f"{allocation}:SYMoffset {PDSCH_START_SYMBOL}",
            f"{allocation}:RBNumber {message.prbs}",
            f"{allocation}:RBOFfset {message.coreset_rb_offset}",
            f"{allocation}:POWer 0",
            f"{allocation}:REPetitions OFF",
            f"{allocation}:STATe ON",
            f"{pdsch}:TYPE F10",
            f"{pdsch}:NCW 1",
            f"{pdsch}:RESalloc T1",
            f"{pdsch}:SBCZero:STATe {'OFF' if message.si_indicator else 'ON'}",
            f"{pdsch}:DMRS:MODE MAN",
            f"{pdsch}:DMRS:CTYPe T1",
            f"{pdsch}:DMRS:TAPos {TYPE_A_POSITION}",
            f"{pdsch}:DMRS:APINdex 2",
            f"{pdsch}:DMRS:LENGth 1",
            f"{pdsch}:DMRS:SEQGen CELLid",
            f"{pdsch}:DMRS:NSID 0",
            f"{pdsch}:DMRS:APSelect AP1000",
            f"{pdsch}:DMRS:POWer 3",
            f"{pdsch}:TXSCheme:CDMData 2",
            f"{pdsch}:PTRS:STATe OFF",
            f"{allocation}:CW0:MOD QPSK",
            f"{allocation}:CW0:PDSCh:CCODing:IMCS {message.mcs}",
            f"{allocation}:CW0:PDSCh:CCODing:RVINdex 0",
            f"{allocation}:CW0:PDSCh:CCODing:TBSFactor S1",
        ])
    return commands


def configuration_commands(messages: list[SiMessage], beam_index: int = SSB_INDEX) -> list[str]:
    """Build the 10 MHz, 15/15 kHz, case-A, table-13-1 index-10 configuration."""
    check_schedule(messages)
    for message in messages:
        if not 0 <= message.bwp_rb_offset <= CARRIER_RBS - message.bwp_rbs:
            raise ValueError(f"{message.name} BWP does not fit inside the carrier.")
        if not 0 <= message.coreset_rb_offset <= message.bwp_rbs - CORESET_RBS:
            raise ValueError(f"CORESET0 does not fit inside the {message.name} BWP.")
    if not 0 <= SSB_RB_OFFSET <= CARRIER_RBS - SSB_RBS:
        raise ValueError("The SSB does not fit inside the carrier.")
    positions = format(8 >> beam_index, "04b")
    commands = [
        "OUTPut1:STATe OFF",
        "SOURce1:IQ:STATe OFF",
        f"{NR}:STATe OFF",
        f"{NR}:PRESet",
        f"{NR}:LINK DOWN",
        f"{NR}:TRIGger:SOURce {TRIGGER_SOURCE}",
        f"{NR}:TRIGger:SEQuence {TRIGGER_MODE}",
        f"{NR}:OUTPut:SEQLen {SEQUENCE_FRAMES}",
        f"{CELL}:CELLid {CELL_ID}",
        f"{CELL}:CBW BW{CHANNEL_BANDWIDTH_MHZ}",
        f"{CELL}:DUMRes:STATe {'ON' if ENABLE_DUMMY_TRAFFIC else 'OFF'}",
        f"{CELL}:TXBW:S15K:USE ON",
        f"{user_bwp(0)}:SCSPacing N15",
        f"{CELL}:TXBW:S30K:USE OFF",
        f"{CELL}:TXBW:POINta {POINT_A_OFFSET_HZ}",
        f"{CELL}:TXBW:S15K:OFFSet 0",
        f"{NR}:NODE:RFPHase:MODE MANual",
        f"{CELL}:PCFReq {RF_FREQUENCY_HZ}",
        f"{CELL}:TAPos {TYPE_A_POSITION}",
        f"{SSB}:SCSPacing N15",
        f"{SSB}:CASE A",
        f"{SSB}:L L4",
        f"{SSB}:POSition:PATTern #B{positions},4",
        f"{SSB}:BSPeriodicty BS{SSB_BURST_PERIOD_MS}",
        f"{SSB}:RBOFfset {SSB_RB_OFFSET}",
        f"{SSB}:SCOFfset {SSB_SUBCARRIER_OFFSET}",
        f"{SSB}:STATe ON",
        f"{SSB}:CCODing:STATe ON",
        f"{SSB}:MIB:STATe OFF",
        f"{SSB}:MIB:SCSC N15_60",
        f"{SSB}:MIB:ASOF:STATe ON",
        f"{SSB}:MIB:CSZero {CORESET_ZERO}",
        f"{SSB}:MIB:SSZero {SEARCH_SPACE_ZERO}",
        f"{SSB}:MIB:CBARred NBAR",
        f"{NR}:UBWP:NUSer {len(messages)}",
    ]
    if ENABLE_DUMMY_TRAFFIC:
        commands.extend([
            # *RST is N30, which is not used by this 15 kHz-only carrier.
            f"{CELL}:DUMRes:SCSPacing N15",
            f"{CELL}:DUMRes:DATA PN9",
            f"{CELL}:DUMRes:MODulation QPSK",
            f"{CELL}:DUMRes:POWer 0",
        ])
    for message in messages:
        bwp = user_bwp(message.user)
        if message.user:
            commands.append(f"{bwp}:SCSPacing N15")
        commands.extend([
            f"{NR}:UBWP:USER{message.user}:UEID 65535",
            f"{NR}:UBWP:USER{message.user}:DSCH:SCRambling:STATe ON",
            f"{bwp}:RBNumber {message.bwp_rbs}",
            f"{bwp}:RBOFfset {message.bwp_rb_offset}",
            f"{bwp}:PDSCh:DMTA:APINdex 2",
            f"{bwp}:PDSCh:SCRambling:STATe OFF",
        ])
    commands.extend([
        f"{NR}:SCHeduling:MODE MAN",
        f"{NR}:SCHeduling:RSSPace OFF",
    ])
    for message in messages:
        commands.extend(
            f"{scheduling_group(subframe, message.user)}:NALLoc 0"
            for subframe in range(10 * SEQUENCE_FRAMES)
        )
    for message in messages:
        commands.extend(coreset_commands(message))
        commands.extend(pdsch_commands(message))
    commands.extend(f"{NR}:UBWP:USER{message.user}:DSCH:CCODing:STATe ON" for message in messages)
    commands.extend([
        f"{NR}:OUTPut:POWer:MODE PSDConst",
        f"{NR}:OUTPut:POWer:RSBW {REFERENCE_BANDWIDTH_HZ}",
        f"SOURce1:FREQuency:CW {RF_FREQUENCY_HZ}",
        f"SOURce1:POWer:LEVel:IMMediate:AMPLitude {RF_LEVEL_DBM}",
    ])
    return commands


def apply_commands(instrument: Instrument, commands: list[str]) -> None:
    """Write the commands, stopping on any rejected setting."""
    for command in commands:
        instrument.write(command)


def expect_token(instrument: Instrument, command: str, expected: str) -> None:
    actual = instrument.query(command)
    if actual.upper() != expected.upper():
        raise RuntimeError(f"{command} returned {actual!r}, expected {expected!r}.")


def check_ssb_offset(instrument: Instrument) -> None:
    delta = float(instrument.query(f"{SSB}:DFReq?"))
    if abs(delta - SSB_DELTA_FREQUENCY_HZ) > 1:
        raise RuntimeError(
            f"{SSB}:DFReq? returned {delta:.0f} Hz, expected {SSB_DELTA_FREQUENCY_HZ} Hz "
            f"(SSref {SSB_REFERENCE_HZ} Hz, RF {RF_FREQUENCY_HZ} Hz). RF remains off."
        )
    mib_offset = float(instrument.query(f"{SSB}:MIB:SCOFfset?"))
    if mib_offset != SSB_SUBCARRIER_OFFSET:
        text = f"MIB subcarrier offset is {mib_offset:g}, SIB1 geometry needs {SSB_SUBCARRIER_OFFSET}."
        logging.warning(text)
        print(f"WARNING: {text}")


def verify_configuration(instrument: Instrument, messages: list[SiMessage], beam_index: int) -> None:
    expect_token(instrument, f"{NR}:SCHeduling:MODE?", "MAN")
    trigger_mode = instrument.query(f"{NR}:TRIGger:SEQuence?").upper()
    if trigger_mode not in {TRIGGER_MODE.upper(), "ARET"}:
        raise RuntimeError(f"Expected {TRIGGER_MODE} trigger mode, received {trigger_mode}.")
    trigger_source = instrument.query(f"{NR}:TRIGger:SOURce?").upper()
    if trigger_source != TRIGGER_SOURCE:
        raise RuntimeError(f"Expected {TRIGGER_SOURCE} trigger source, received {trigger_source}.")
    for command, expected in (
        (f"{NR}:STATe?", 1),
        (f"{NR}:OUTPut:SEQLen?", SEQUENCE_FRAMES),
        (f"{NR}:UBWP:NUSer?", len(messages)),
        (f"{CELL}:CELLid?", CELL_ID),
        (f"{CELL}:DUMRes:STATe?", int(ENABLE_DUMMY_TRAFFIC)),
        (f"{CELL}:TXBW:S15K:USE?", 1),
        (f"{CELL}:TXBW:S30K:USE?", 0),
        (f"{CELL}:TXBW:S15K:NRB?", CARRIER_RBS),
        (f"{CELL}:TXBW:POINta?", POINT_A_OFFSET_HZ),
        (f"{CELL}:TXBW:S15K:OFFSet?", 0),
        (f"{CELL}:TAPos?", TYPE_A_POSITION),
        (f"{SSB}:RBOFfset?", SSB_RB_OFFSET),
        (f"{SSB}:SCOFfset?", SSB_SUBCARRIER_OFFSET),
        (f"{SSB}:MIB:CSZero?", CORESET_ZERO),
        (f"{SSB}:MIB:SSZero?", SEARCH_SPACE_ZERO),
        (f"{SSB}:MIB:SFOFfset?", 0),
        (f"{NR}:OUTPut:POWer:RSBW?", REFERENCE_BANDWIDTH_HZ),
        ("SOURce1:FREQuency:CW?", RF_FREQUENCY_HZ),
        ("SOURce1:POWer:LEVel:IMMediate:AMPLitude?", RF_LEVEL_DBM),
    ):
        instrument.expect_number(command, expected)
    if ENABLE_DUMMY_TRAFFIC:
        expect_token(instrument, f"{CELL}:DUMRes:SCSPacing?", "N15")
        expect_token(instrument, f"{CELL}:DUMRes:DATA?", "PN9")
        expect_token(instrument, f"{CELL}:DUMRes:MODulation?", "QPSK")
        instrument.expect_number(f"{CELL}:DUMRes:POWer?", 0)
    check_ssb_offset(instrument)
    for command, token in (
        (f"{CELL}:CBW?", f"BW{CHANNEL_BANDWIDTH_MHZ}"), (f"{SSB}:SCSPacing?", "N15"),
        (f"{SSB}:CASE?", "A"), (f"{SSB}:MIB:SCSC?", "N15_60"),
        (f"{SSB}:BSPeriodicty?", f"BS{SSB_BURST_PERIOD_MS}"),
    ):
        expect_token(instrument, command, token)
    pattern, width = next(csv.reader([instrument.query(f"{SSB}:POSition:PATTern?")]))
    pattern = pattern.strip().upper()
    base = {"#H": 16, "#B": 2}.get(pattern[:2])
    if base is None or int(width) != 4 or int(pattern[2:], base) != 8 >> beam_index:
        raise RuntimeError("The SSB beam mask does not match the requested beam index.")
    for message in messages:
        bwp = user_bwp(message.user)
        instrument.expect_number(f"{NR}:UBWP:USER{message.user}:UEID?", 65535)
        instrument.expect_number(f"{NR}:UBWP:USER{message.user}:DSCH:SCRambling:STATe?", 1)
        instrument.expect_number(f"{NR}:UBWP:USER{message.user}:DSCH:CCODing:STATe?", 1)
        instrument.expect_number(f"{bwp}:PDSCh:SCRambling:STATe?", 0)
        expect_token(instrument, f"{bwp}:SCSPacing?", "N15")
        instrument.expect_number(f"{bwp}:RBNumber?", message.bwp_rbs)
        instrument.expect_number(f"{bwp}:RBOFfset?", message.bwp_rb_offset)
        for subframe in range(10 * SEQUENCE_FRAMES):
            if subframe in message.subframes:
                verify_allocation(instrument, message, subframe)
            else:
                instrument.expect_number(f"{scheduling_group(subframe, message.user)}:NALLoc?", 0)


def verify_allocation(instrument: Instrument, message: SiMessage, subframe: int) -> None:
    fill_cces = fill_unused_cces()
    group = scheduling_group(subframe, message.user)
    coreset = f"{group}:ALLoc0"
    if instrument.query(f"{coreset}:CONTent?").upper() not in {"COR", "CORESET"}:
        raise RuntimeError(f"No {message.name} CORESET in subframe {subframe}.")
    for field, expected in (
        ("SLOT", 0), ("SYMoffset", 0), ("SYMNumber", CORESET_SYMBOLS),
        ("RBNumber", CORESET_RBS), ("RBOFfset", message.coreset_rb_offset), ("STATe", 1),
        ("CS:DCCes:STATe", int(fill_cces)),
        ("CS:ID", 0), ("CS:DCI0:CPDSch", 0),
        ("CS:DCI0:RNTI", 65535), ("CS:DCI0:FRDRes", message.riv),
        ("CS:DCI0:TIDRes", TIME_DOMAIN_ROW), ("CS:DCI0:VTPRb", 0),
        ("CS:DCI0:TB1:MCS", message.mcs), ("CS:DCI0:TB1:RV", 0),
        ("CS:DCI0:SIINd", int(message.si_indicator)),
    ):
        instrument.expect_number(f"{coreset}:{field}?", expected)
    if fill_cces:
        expect_token(instrument, f"{coreset}:CS:DCCes:DATA?", "PN9")
    expect_token(instrument, f"{coreset}:CS:DCI0:SSP?", message.search_space)
    expect_token(instrument, f"{coreset}:REPetitions?", "OFF")
    expect_token(instrument, f"{coreset}:FACTs?", "NONE")
    instrument.expect_number(f"{group}:NALLoc?", 2)
    pdsch = f"{group}:ALLoc1"
    if instrument.query(f"{pdsch}:CONTent?").upper() not in {"PDS", "PDSC", "PDSCH"}:
        raise RuntimeError(f"No generated {message.name} PDSCH in subframe {subframe}.")
    for field, expected in (
        ("SLOT", 0), ("SYMoffset", PDSCH_START_SYMBOL), ("SYMNumber", PDSCH_SYMBOLS),
        ("RBOFfset", message.coreset_rb_offset), ("RBNumber", message.prbs),
        ("STATe", 1), ("CW0:PHYSbits", message.physical_bits),
        ("CW0:PDSCh:CCODing:IMCS", message.mcs), ("CW0:PDSCh:CCODing:RVINdex", 0),
        ("PDSCh:TXSCheme:CDMData", 2),
    ):
        instrument.expect_number(f"{pdsch}:{field}?", expected)
    instrument.expect_number(f"{pdsch}:PDSCh:SBCZero:STATe?", int(not message.si_indicator))
    for field, expected in (
        ("NSID", 0), ("LENGth", 1), ("TAPos", TYPE_A_POSITION), ("APINdex", 2),
    ):
        instrument.expect_number(f"{pdsch}:PDSCh:DMRS:{field}?", expected)
    expect_token(instrument, f"{pdsch}:PDSCh:DMRS:SEQGen?", "CELL")
    expect_token(instrument, f"{pdsch}:PDSCh:DMRS:CTYPe?", "T1")
    expect_token(instrument, f"{pdsch}:PDSCh:DMRS:APSelect?", "AP1000")
    expect_token(instrument, f"{pdsch}:PDSCh:DMRS:SLTSymbols?", "3,7,11")
    expect_token(instrument, f"{pdsch}:PDSCh:TYPE?", "F10")
    expect_token(instrument, f"{pdsch}:MAPType?", "A")
    expect_token(instrument, f"{pdsch}:REPetitions?", "OFF")
    expect_token(instrument, f"{pdsch}:FACTs?", "NONE")
    check_transport_block(instrument.query(f"{pdsch}:INFO?"), message)


def open_time_plan(instrument: Instrument) -> None:
    """Show the 5G NR Time Plan; a failure only warns because RF is already verified."""
    try:
        instrument.write(f'DISPlay:DIALog:OPEN "{TIME_PLAN_DIALOG}"')
    except RuntimeError as error:
        logging.warning("5G NR Time Plan not opened: %s", error)
        print(f"WARNING: The 5G NR Time Plan could not be opened: {error}", file=sys.stderr)
        return
    print(f"5G NR Time Plan opened. {TIME_PLAN_NOTE}")


def summary_lines(messages: list[SiMessage], beam_index: int) -> list[str]:
    gscn = sync_raster_gscn(SSB_REFERENCE_HZ)
    raster = f"GSCN {gscn}" if gscn is not None else "NOT on the sync raster"
    lines = [
        f"SSref {SSB_REFERENCE_HZ / 1e6:.2f} MHz ({raster}), {SUBCARRIER_SPACING_HZ // 1000} kHz SCS, "
        f"{CHANNEL_BANDWIDTH_MHZ} MHz, PCI {CELL_ID}, beam {beam_index}, "
        f"{SSB_BURST_PERIOD_MS} ms SSB period.",
        f"Point A {POINT_A_HZ / 1e6:.3f} MHz; carrier centre and RF {RF_FREQUENCY_HZ / 1e6:.3f} MHz; "
        f"SSB {SSB_DELTA_FREQUENCY_HZ / 1e3:+.0f} kHz from RF "
        f"(RB offset {SSB_RB_OFFSET}, subcarrier offset {SSB_SUBCARRIER_OFFSET}).",
        f"CORESET0 index {CORESET_ZERO}: {CORESET_RBS} RB x {CORESET_SYMBOLS} symbols, "
        f"carrier RB offset {CORESET_RB_OFFSET}; search space zero {SEARCH_SPACE_ZERO}.",
        "Manual scheduling: explicit PDSCH allocations; SIB1 DMRS uses CORESET0, SIB2/SIB4 Point A.",
        f"{SEQUENCE_FRAMES}-frame ({SEQUENCE_FRAMES * 10} ms) sequence, PBCH SFN 0-{SEQUENCE_FRAMES - 1}; "
        "full PBCH SFN counting is not requested.",
        "Dummy traffic: ON (15 kHz PN9/QPSK in unused REs, relative power 0 dB; unused CORESET CCEs "
        f"{'filled' if ENABLE_DUMMY_CCES else 'empty'})."
        if ENABLE_DUMMY_TRAFFIC else "Dummy traffic: OFF (unused REs and CORESET CCEs empty).",
    ]
    for message in messages:
        subframes = ", ".join(str(subframe) for subframe in message.subframes)
        window = ""
        if message.si_message is not None:
            start = si_window_start(message.si_message)
            window = (
                f"SI message {message.si_message}, window SFN mod {SI_PERIODICITY_FRAMES} = "
                f"{start // SLOTS_PER_FRAME}-{(start + SI_WINDOW_SLOTS - 1) // SLOTS_PER_FRAME}; "
            )
        lines.append(
            f"{message.name} (USER{message.user}): {window}{len(message.bits)} bits, MCS {message.mcs}, "
            f"{message.prbs} PRB (RIV {message.riv}), subframes {subframes}, "
            f"{message.search_space} AL{message.aggregation_level}; "
            f"BWP {message.bwp_rbs} RB at carrier RB {message.bwp_rb_offset}, "
            f"CORESET/PDSCH offset {message.coreset_rb_offset} within BWP."
        )
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ip", default=SMW_IP)
    parser.add_argument("--beam-index", type=int, choices=range(4), default=SSB_INDEX)
    parser.add_argument("--dry-run", action="store_true", help="Print SCPI without connecting")
    parser.add_argument("--rf-on", action="store_true", help="Compatibility option; RF is enabled by default")
    args = parser.parse_args()
    ipaddress.IPv4Address(args.ip)
    if not -145 <= RF_LEVEL_DBM <= 0:
        raise ValueError("RF_LEVEL_DBM must be between -145 and 0 dBm.")
    if not 0 < RF_FREQUENCY_HZ <= 3_000_000_000:
        raise ValueError("This case-A/L4 configuration requires RF frequency <= 3 GHz.")
    if SSB_BURST_PERIOD_MS not in (5, 10, 20, 40, 80, 160):
        raise ValueError("The SSB burst period must be 5, 10, 20, 40, 80 or 160 ms.")
    if SEQUENCE_FRAMES * 10 % SSB_BURST_PERIOD_MS:
        raise ValueError(
            f"The {SEQUENCE_FRAMES * 10} ms sequence must hold a whole number of SSB periods."
        )
    messages = si_messages(args.beam_index)
    commands = configuration_commands(messages, args.beam_index)
    print("\n".join(summary_lines(messages, args.beam_index)))
    if args.beam_index != 0:
        print("WARNING: SIB1 ssb-PositionsInBurst advertises only SSB 0; a UE will not search other beams.")
    if args.dry_run:
        print("\n".join(commands))
        for message in messages:
            print(f"Create {message.data_list} ({len(message.bits)} bits) if absent or different; "
                  f"assign it to USER{message.user}.")
        print(f"{NR}:STATe ON")
        print("Verify numerology, MIB, SSB offset, beam mask, every CORESET, "
              "PDSCH allocations and transport blocks.")
        print("SOURce1:IQ:STATe ON")
        print("OUTPut1:STATe ON")
        print("Verify I/Q modulation and RF state are both ON.")
        print("RF and Mod after verification: ON")
        print(f'DISPlay:DIALog:OPEN "{TIME_PLAN_DIALOG}"')
        print(TIME_PLAN_NOTE)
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
        changed = True
        apply_commands(instrument, commands)
        for message in messages:
            ensure_data_list(instrument, message)
            select_data_list(instrument, message)
        instrument.write(f"{NR}:STATe ON")
        verify_configuration(instrument, messages, args.beam_index)
        instrument.write("SOURce1:IQ:STATe ON")
        instrument.write("OUTPut1:STATe ON")
        instrument.expect_number("SOURce1:IQ:STATe?", 1)
        instrument.expect_number("OUTPut1:STATe?", 1)
        successful = True
        print("SIB1/SIB2/SIB4 configuration verified; RF ON, Mod ON.")
        for message in messages:
            print(f"{message.name}: {message.data_list}")
        open_time_plan(instrument)
        print(f"Log: {LOG_FILE}")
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
        logging.exception("SIB1/SIB2/SIB4 configuration failed")
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)
