# SMW200A SIB1 Configuration

## Waveform Specifications

These are the current script defaults for the full SIB1 configuration (stage 3
for the 30 kHz scripts). Script constants and command-line options can change
these defaults. Slot and symbol indices below are zero-based.

- **10 MHz / 15 kHz:** [configure_sib1_SCS15kHz_CBW10MHz.py](configure_sib1_SCS15kHz_CBW10MHz.py).
- **30 MHz / 30 kHz:** [configure_sib1_SCS30kHz_CBW30MHz.py](configure_sib1_SCS30kHz_CBW30MHz.py).
- **100 MHz / 30 kHz:** [configure_sib1_SCS30kHz_CBW100MHz.py](configure_sib1_SCS30kHz_CBW100MHz.py).

A fourth script,
[configure_sib1_sib2_sib4_SCS15kHz_CBW10MHz_SSref884p55MHz.py](configure_sib1_sib2_sib4_SCS15kHz_CBW10MHz_SSref884p55MHz.py),
generates a separate band-n5 profile (SSref 884.55 MHz, PCI 48) that carries
SIB1, SIB2 and SIB4. It is not part of the table below; see
[SIB1, SIB2 and SIB4 Script](#sib1-sib2-and-sib4-script-ssref-88455-mhz).

| Parameter | 10 MHz / 15 kHz | 30 MHz / 30 kHz | 100 MHz / 30 kHz |
| --- | --- | --- | --- |
| RF frequency | 880 MHz | 2593 MHz | 2593 MHz |
| RF reference level | -60 dBm | -60 dBm | -60 dBm |
| SSB / PDCCH / PDSCH SCS | 15 / 15 / 15 kHz | 30 / 30 / 30 kHz | 30 / 30 / 30 kHz |
| Physical cell ID | 400 | 400 | 400 |
| Waveform sequence | 2 radio frames (20 ms) | 2 radio frames (20 ms) | 2 radio frames (20 ms) |
| Slot duration | 1 ms | 0.5 ms | 0.5 ms |
| Carrier RB count | 52, explicitly checked | Preset-derived; not explicitly set | Preset-derived; not explicitly set |
| Point A relative to RF | -4.68 MHz, explicitly set | Preset-derived | Preset-derived |
| SSB case / maximum positions | A / L4 | B / L4 | B / L4 |
| Active SSB mask / beam index | `1000` / 0 by default; selectable 0-3 | `0100` / 1 | `0100` / 1 |
| SSB burst period | 20 ms | 20 ms | 20 ms |
| SSB RB offset / subcarrier offset (SCPI values) | 16 / 0 | 29 / 0 | 126 / 6 |
| MIB common-SCS token | `N15_60` | `N30_120` | `N30_120` |
| MIB CORESET Zero / Search Space Zero | 7 / 4 | 10 / 4 | 10 / 4 |
| Downlink BWP size / RB offset | 48 / 0 | 48 / 17 | 48 / 114 |
| CORESET0 allocation | 48 RB, symbol 0 | 48 RB, symbol 0 | 48 RB, symbol 0 |
| PDCCH/PDSCH slots within the first frame | 5 and 6 for beam 0 | 11 and 12 | 11 and 12 |
| Allocation start times within the 20 ms sequence | 5 and 6 ms for beam 0 | 5.5 and 6 ms | 5.5 and 6 ms |
| PDSCH allocation | 10 RB, symbols 2-13 | 10 RB, symbols 2-13 | 10 RB, symbols 2-13 |
| PDSCH RB offset relative to BWP | 0 | 0 | 0 |
| DMRS Type-A position | 2 | 2 | 2 |
| Transport block / coded physical bits | 984 / 2160 bits | 984 / 2160 bits | 984 / 2160 bits |
| Power mode | Constant PSD | Constant PSD | Constant PSD |
| PSD reference bandwidth | 8.64 MHz | 17.28 MHz | 17.28 MHz |
| Trigger mode / source | Armed retrigger / EGT1 | Armed retrigger / EGT1 | Armed retrigger / EGT1 |

All three profiles use downlink Cell0, User0, BWP0 and automatic scheduling with
DCI-generated PDSCH. The common PDCCH settings are SI-RNTI 65535, DCI format 1_0,
CSS0, aggregation level 8, candidate index 0, frequency-domain resource value
432, time-domain resource index 0, MCS 6, and redundancy version 0.

For the 15 kHz script, `--beam-index i` moves the two monitoring slots to
`5 + i` and `6 + i` in even SFNs. For both 30 kHz scripts, the two occasions
are subframe 5 / slot 1 and subframe 6 / slot 0, corresponding to frame slots
11 and 12. The 30 kHz scripts also provide stages 0-2; those intermediate
configurations do not all carry SIB1 (stage 2 uses PN9).

All three scripts use the stored SIB1 payload and share
`/var/user/SIB1_padded.dm_iqd` when zero padding is needed. The known source
contains 832 bits and is padded with 152 zeros to 984 bits. Successful full
configuration runs enable RF and I/Q after verification; dry runs never connect.

These settings describe the generated waveform, not a regenerated SIB1 message
or a guarantee of UE camping. The stored SIB1 advertises n25, whereas neither
880 MHz nor 2593 MHz is in the n25 downlink band. Its advertised carrier geometry
must also agree with the selected profile; zero padding does not update ASN.1
fields. The 30 kHz carrier grids and Point A settings depend on the instrument
preset and must not be inferred solely from channel bandwidth.

## Separate 15 kHz Script

`configure_sib1_SCS15kHz_CBW10MHz.py` configures a separate, self-contained 15 kHz
profile. All three top-level configuration scripts use the shared instrument file
`/var/user/SIB1_padded.dm_iqd`, creating it only if absent. Existing contents must
match the source plus zero padding; a mismatch stops configuration without
overwriting the file. The original SIB1 bits are reused, not ASN.1-regenerated;
its 832 bits are padded with 152 zeros in the separate list.

- 15 kHz SCS for SSB, PDCCH, and PDSCH; SSB case A.
- 10 MHz carrier with 52 RB, matching the stored SIB1's numerology. A 100 MHz
  FR1 carrier is not supported at 15 kHz SCS.
- PCI 400, RF 880 MHz, -60 dBm reference level, 20 ms SSB repetition.
- One selectable beam, default index 0. Use `--beam-index 1` for index 1.
- CORESET Zero 7 from TS 38.213 table 13-1: 48 RB, one symbol, 16-RB offset
  below SSB. SSB starts at RB 16; the aligned 48-RB BWP starts at RB 0.
- Point A is explicitly set to -4.68 MHz relative to the carrier, with zero
  usable-grid offset. This centers the 52-RB grid and the 20-RB SSB on the
  configured RF frequency. The script checks the computed SSB delta frequency
  is zero before RF is enabled.
- Search Space Zero 4: beam 0 monitors slots 5/6 (5/6 ms); beam 1 monitors
  slots 6/7 (6/7 ms), in even frames. These are 1 ms slots, not the 0.5 ms
  slots of the 30 kHz profile.
- PDSCH stays at 10 RB, symbols 2-13, MCS 6, 984-bit transport block.
- Constant-PSD reference bandwidth is 8.64 MHz (48 x 12 x 15 kHz).

```powershell
python configure_sib1_15khz.py --dry-run
python configure_sib1_15khz.py
python configure_sib1_15khz.py --beam-index 1
```

Successful non-dry runs of the 15 kHz script leave RF and Mod ON automatically.
Both switch states are read back before success is reported. `--rf-on` is still
accepted for compatibility, but is no longer required. A failed configuration or
output-state check triggers shutdown attempts; dry runs never connect or enable RF.
The new profile has been checked offline with mocked driver readbacks; it has not been
applied to the instrument. The existing live waveform was not changed.
The earlier +720 kHz SSB readback came from Point A remaining at -4.32 MHz
while the SSB started at RB 18. The corrected calculation is
`-4.68 MHz + (16 + 10) x 180 kHz = 0 Hz`.
The original SIB1 is still preserved and advertises `offsetToPointA=18`, whereas
the centered waveform now requires 16. The SIB1 contents must be aligned with
this changed geometry for a fully consistent cell; zero padding does not update
ASN.1 fields.
The stored SIB1 still advertises n25, while the 880 MHz default is
outside n25. Set the top-level RF frequency appropriately for your test; changing
SCS alone does not resolve that band mismatch or guarantee successful UE camping.

## Incremental SIB1 Restoration

The basic NR test worked on the instrument. The script now defaults to stage 3,
controlled by `CONFIGURATION_STAGE` at the top or `--stage`. Stage 1 adds six
carrier-prerequisite commands to the working basic waveform: two-frame sequence,
PCI 400, the script's 30 or 100 MHz bandwidth, manual RF phase compensation, compensation frequency
2.593 GHz, and DMRS Type-A position 2. Readbacks check the numeric settings and
bandwidth. Stages 0 and 1 retain -60 dBm average RF level.

Stage 2 enables the guide's SSB/MIB/BWP settings and CORESET0/PDCCH with
Auto/DCI-generated PDSCH in slots 11 and 12 of the first frame. Their start
times are 5.5 ms and 6.0 ms into the 20 ms waveform; use a capture of at least
20 ms to observe the pair. PDCCH occupies symbol 0 over 48 RB; PDSCH occupies
symbols 2 through 13 over 10 RB. Both start at BWP-relative RB 0 (carrier RB
17 in the 30 MHz script, or 114 in the 100 MHz script).

Only SSB beam index 1 is enabled (`0100`), with a 20 ms SSB burst period.
For Search Space Zero 4, O=5, M=1, and 30 kHz SCS, index 1 gives monitoring
slots 11 and 12. The allocations belong to subframes 5 and 6, each using
allocation index 0. Two monitoring occasions do not mean two SSB beams.
These updated radio settings have been checked offline, not applied live.

Stage 2 uses PN9 test data, not the SIB1 file. It checks PDCCH configuration,
generated PDSCH geometry, and the 984-bit transport-block size before RF is
enabled. `--data-list` is ignored in stage 2. Actual SIB1 decoding is not expected
with PN9 data.
Constant-PSD power uses a -60 dBm reference over 17.28 MHz: expected active burst
powers are about -60 dBm PDCCH, -63.8 dBm SS/PBCH, and -66.8 dBm PDSCH.

Stage 3 replaces PN9 with the stored SIB1 list. The original file was read from
the instrument and contains 832 bits. The scripts reuse the shared
984-bit copy with 152 appended zeros, creating it only if absent and leaving
the original untouched. Larger
than 984-bit lists are rejected. The live replacement was checked bit-for-bit,
and PDCCH/PDSCH readbacks passed. ASN.1 contents and UE decoding are not verified.

```powershell
python configure_sib1.py --dry-run
python configure_sib1.py --stage 3 --rf-on
python configure_sib1.py --stage 2 --rf-on
python configure_sib1.py --stage 1 --rf-on
python configure_sib1.py --stage 0 --rf-on
```

Stage 0 retains the working basic NR setup. RF stays off unless `--rf-on` is
passed. All stages preset only the NR5G application, not the entire instrument.
The prior log's last configuration write before the connection reset was
`CARDeply LT3`; no stage sends that command. The reboot's cause has not been
established. Payload replacement and channel readbacks have been tested on the
instrument without reapplying the full configuration or changing deployment.

Python automation for the attached SMW-K144 SIB1 configuration guide, path A,
Cell0, User0, BWP0. Uses the official R&S driver for SCPI transport and its
built-in socket backend, so a separate VISA installation is not required.
Python 3.10 or newer is required.

## Python Dependencies

All four configuration scripts (including the SIB1/SIB2/SIB4 script) require the
official R&S SMW driver package, `RsSmw`. Install it using the same Python
interpreter that will run the scripts:

```powershell
python -m pip install RsSmw
```

Pip installs the driver's dependencies automatically. No separate VISA runtime
is needed because the scripts use the driver's built-in socket backend.

The remaining imports (`argparse`, `csv`, `dataclasses`, `hashlib`, `ipaddress`,
`json`, `logging`, `math`, `pathlib`, `re`, `sys`, and `typing`) are part of
Python's standard library and do not need to be installed separately.

## Before Running

- Back up the instrument configuration. The script presets the NR5G application
  on path A and replaces its scheduling. It does not perform an instrument-wide
  reset or configure additional SIBs, which the guide describes only optionally.
- The instrument must have SMW-K144 and firmware >= 4.70.026.51. TCP port 5025
  must be reachable. File access uses SCPI and does not require FTP credentials.
- Set `SMW_IP` at the top of `configure_sib1.py`; it defaults to `172.16.40.123`.
  RF frequency, RF level, and the payload path are also configurable there.
- The script uses the existing native data list from
  `ftp://instrument@172.16.40.123/user/sampleSib1_n25.dm_iqd`, not a local text
  file. `SIB1_DATA_LIST` defaults to `/var/user/sampleSib1_n25.dm_iqd`; this path
  was verified by reading the native file over SCPI. If necessary, set the exact
  instrument-local path at the top or pass it using `--data-list`.
- Stage 3 reads native packed bits before reconfiguration and creates a padded
  copy when the source is shorter than 984 bits. No original file is overwritten.
  Repeated runs reuse `/var/user/SIB1_padded.dm_iqd` after checking its contents.
  Existing UUID-named padded copies are left untouched and are no longer created.
- Baseband is disabled while switching the data source. The instrument requires
  `DSCH:DATA DLISt` before the `DSCH:DLISt` filename assignment. The NR selector
  receives the extensionless name `/var/user/SIB1_padded`; native file access and
  the DM editor still use `.dm_iqd`. The script checks both the source mode and
  retained filename, accepting extensionless readback.
- The stored SIB1's cell and radio parameters must agree with this configuration.
  Selecting the `n25` sample does not change the guide's 2.593 GHz frequency,
  bandwidth, or other radio settings. Payload compatibility requires verification.

## Run

```powershell
python configure_sib1.py --dry-run
python configure_sib1.py
```

The last command applies stage 3 with the stored SIB1 payload and runs readback
checks, but leaves RF off. To enable RF after verification:

```powershell
python configure_sib1.py --rf-on
```

Use a properly attenuated conducted connection or a shielded setup suitable for
the configured output level. `RF_LEVEL_DBM` defaults to a -60 dBm reference
level. RF is never enabled by a dry run.
To override the top-level IP for one run, add `--ip 172.16.40.123`.

## Configuration and Checks

- 2.593 GHz, downlink, PCI 400, 100 MHz carrier, 30 kHz SCS.
- Two-frame sequence; SSB case B, positions `0100` (beam index 1 only), 20 ms repetition,
  RB offset 126 and subcarrier offset 6.
- Structured MIB, CORESET Zero 10, Search Space Zero 4, cell not barred.
- Initial BWP: 48 RB at offset 114; DMRS Type A additional position index 2.
- CORESET0: slots 11 and 12 in the first frame, symbol 0, 48 RB, duration 1.
- Each DCI: format 1_0, SI-RNTI 65535, Type0 CSS, aggregation 8, CCE index 0,
  RIV 432, time-domain index 0, MCS 6, RV 0, SIB1 indicator 0.
- Auto/DCI creates both PDSCH allocations: BWP-relative RB offset 0, 10 RB,
  start symbol 2, length 12. The two occasions repeat as a pair every 20 ms.
- Constant PSD, 17.28 MHz reference bandwidth. The guide's expected active
  burst powers at 0 dBm reference are 0 dBm CORESET0, about -3.8 dBm SS/PBCH,
  and about -6.8 dBm PDSCH; these are not sequence-average powers.

Unspecified parameters retain the NR5G application's preset values, as in the
guide. Each write waits for completion and checks the error queue. The script
checks key readbacks, generated PDSCH geometry, physical bit count 2160, and a
984-bit transport block before enabling RF. It parses the PDSCH `INFO?` JSON;
if your firmware returns a different JSON schema, it stops with RF off and logs
the response instead of silently accepting an unknown transport-block size.

The command/readback log is `smw_sib1.log` beside the script. A configuration
failure triggers attempts to disable RF and I/Q, but does not restore the prior
configuration. If the connection is lost, output-off cannot be guaranteed;
check the instrument locally. Successful settings remain active after disconnect.
UE decoding, actual RF powers, and firmware-specific command behavior require
hardware validation.


## Offline Check

```powershell
python configure_sib1.py --dry-run --stage 3
```

## SIB1, SIB2 and SIB4 Script (SSref 884.55 MHz)

`configure_sib1_sib2_sib4_SCS15kHz_CBW10MHz_SSref884p55MHz.py` is self-contained and
follows the command order of the 15 kHz script. It generates a 10 MHz, 15 kHz NR
downlink whose SSB is at SSref 884.55 MHz and which carries three system-information
messages: SIB1 on User0, SIB2 on User1 and SIB4 on User2. The payloads are the hex
strings `SIB1_HEX`, `SIB2_HEX` and `SIB4_HEX` at the top of the script. The file name
is unchanged from the SIB1/SIB2 version. The script does not use or modify
`/var/user/SIB1_padded.dm_iqd`.

| Parameter | Value |
| --- | --- |
| SSref (SSB centre) | 884.55 MHz (GSCN 2211) |
| SCS (SSB / PDCCH / PDSCH) | 15 kHz |
| SSB case / burst period | A / 20 ms |
| Physical cell ID | 48 |
| SSB beam index | 0 (mask `1000`); `--beam-index` accepts 0-3 |
| Carrier | 10 MHz, 52 RB, Point A 880.320 MHz |
| RF frequency (carrier centre) | 885.000 MHz, -60 dBm reference level |
| SSB relative to RF | -450 kHz (RB offset 13, subcarrier offset 6) |
| MIB CORESET Zero / Search Space Zero | 10 / 2 |
| CORESET0 | 48 RB x 3 symbols, starting at carrier RB 1 |
| User0 / User1 and User2 BWP | 48 RB at carrier RB 1 / 52 RB at carrier RB 0 |
| PDSCH symbols / DMRS Type-A position | 3-13 (11 symbols) / 3 |
| PDSCH DMRS reference | SIB1: lowest CORESET0 RB; SIB2 and SIB4: Point A |
| SIB1 (User0) | 928 bits, MCS 6, 11 PRB, RIV 480, CSS0, AL8, subframes 2, 3, 22, 23, 42 and 43 |
| SIB2 (User1) | 192 bits, MCS 7, 2 PRB, RIV 48, CSS0A, AL4, SI indicator 1, subframes 7, 8, 12 and 13 |
| SIB4 (User2) | 480 bits, MCS 3, 10 PRB, RIV 432, CSS0A, AL4, SI indicator 1, subframes 47, 48, 52 and 53 |
| Sequence / PBCH SFN | 6 frames (60 ms), SFN 0-5 / full SFN counting is not requested |
| Trigger | Armed retrigger on external global trigger 1 (`ARETrigger`, `EGT1`) |
| Power mode / reference bandwidth | Constant PSD / 8.64 MHz |

SSref is the SSB's reference frequency (the centre of its 20 RB), not the RF
frequency. The geometry follows from the SIB1: it advertises band n5, a 52-RB
15 kHz carrier, `offsetToPointA 13`, CORESET Zero 10, and Search Space Zero 2.
With the SSB at RB 13 and subcarrier offset 6, Point A is
`884.55 MHz - (13 x 12 + 6 + 120) x 15 kHz = 880.320 MHz`, which is exactly 45 MHz
(the n5 duplex spacing) above the SIB1's uplink Point A of 835.32 MHz. The carrier
centre, which the script writes as the RF and phase-compensation frequency, is
`880.320 MHz + 26 RB x 180 kHz = 885.000 MHz`. The SSB therefore sits 450 kHz below
the RF frequency, and Point A is set to -4.68 MHz relative to it. The carrier,
880.32-889.68 MHz, lies inside the n5 downlink band.

Scheduling is manual, with an explicit CORESET and PDSCH for each message.
Automatic DCI-to-PDSCH creation is disabled. All messages use SI-RNTI 65535
(including the manual PDSCH user ID), DCI format 1_0, candidate index 0,
time-domain row 0, and redundancy version 0. The
PDSCH starts at symbol 3, after the 3-symbol CORESET, and spans 11 symbols. That
matches the first entry (start symbol 3, length 11) of the SIB1 time-domain allocation
list.

The separate BWPs and manual allocations avoid two generator-side problems
observed on firmware 5.50.042.88:

- The previous shared 48-RB BWP at carrier RB 1 made SIB2's generated DMRS use
  that BWP start. Type0A SI requires Point A instead (TS 38.211, 7.4.1.1.2).
  User1 (and now User2) uses SIB1's advertised initial DL BWP: 52 RB at CRB 0
  (`locationAndBandwidth 14025`). Their PDSCHs explicitly disable
  `SBCZero:STATe`, selecting Point A. SIB1 retains its CORESET0 reference.
- With that 52-RB BWP, automatic scheduling interpreted SIB2 RIV 48 as RB offset
  48, rather than the required two PRBs at carrier RB 1. DCI 1_0 in a common
  search space uses the configured CORESET0 width of 48 RB (TS 38.214, 5.1.2.2.2).
  The transmitted RIV remains 48; the explicit PDSCH is placed at BWP offset 1,
  length 2. SIB1 similarly keeps RIV 480 and its original 11-PRB allocation.

Scheduling mode is global, so every PDSCH is explicit. All preset allocations
are cleared after selecting manual mode, avoiding its default slot-repeated
allocation. DMRS is single-symbol type 1 on symbols 3, 7 and 11, with antenna
port 1000, two CDM groups without data, scrambling ID 48 and `n_SCID = 0`.
Unsupported Type0A settings now stop configuration rather than falling back to
Type0, which has different DMRS-reference semantics.

- SIB1 uses the Type0 common search space, aggregation level 8, in subframes `2 + i`
  and `3 + i` of each even frame (0, 2 and 4) for beam `i` (search space zero 2:
  O=2, M=1).
- SIB2 uses the Type0A common search space, aggregation level 4 and SI indicator 1.
  The SIB1 schedules it as the first SI message (`si-Periodicity rf128`,
  `si-WindowLength s20`), so its window is slots 0-19 from every SFN with
  `SFN mod 128 = 0`. Only SSB 0 is advertised, so every Type0A occasion (each slot,
  symbol 0) in the window belongs to beam 0. SIB2 is sent in subframes 7 and 8
  (the even frame) and 12 and 13 (the odd frame). The user confirmed successful
  detection when testing each frame's pair separately; the script enables both
  pairs by default.
- SIB4 also uses Type0A, aggregation level 4 and SI indicator 1. SIB1 lists it as the
  third SI message, so its window starts `x = (3 - 1) x 20 = 40` slots after
  `SFN mod 128 = 0` (TS 38.331, 5.2.2.3.2), which is SFN 4-5. It reuses SIB2's
  in-window slot offsets: subframes 47 and 48 (SFN 4) and 52 and 53 (SFN 5). The
  480-bit payload is exactly one transport block at MCS 3 with 10 PRB (RIV 432).
  SIB4 has its own user and data list because data sources are not restarted per
  allocation; one list per payload keeps each transport block aligned.
- SIB1 also advertises SIB3, SIB5 and SIB9 (SI messages 2, 4 and 5; windows
  SFN 2-3, 6-7 and 8-9). They are not sent.
- The script checks that no two messages share a subframe, all subframes fall inside
  the sequence, and each SI message lies inside its window.
- PRB counts and RIVs are computed from the TS 38.214 transport-block-size rules
  (QPSK, 11 symbols, 36 RE per PRB reserved for DMRS) so each message fills exactly
  one transport block. At run time the PDSCH `INFO?` transport-block size must equal
  the payload length. The script also checks the DCI RIV/MCS against the explicit
  allocation, DMRS settings, allocation conflicts, and absence of extra allocations.

The waveform repeats every 60 ms: SSB and SIB1 in frames 0, 2 and 4, SIB2 in
frames 0-1 and SIB4 in frames 4-5. The length is derived from the SI windows as
the smallest whole number of 20 ms SSB periods reaching the end of SIB4's window.
This is a short test waveform, not a full implementation of the 128-frame SI
schedule advertised in SIB1. Full PBCH SFN counting is not requested: the added
`SCHeduling:SFN:STATe ON` command was rejected in the hardware runs, accompanied
by a missing-license warning. The script no longer sends that command or queries
its state. The installed options reported by `*OPT?` include SMW-K144; no
additional full-SFN feature is attempted.

With sequence-based SFN handling, the 6-frame waveform is expected to repeat
SFN 0-5 (start offset 0), rather than a continuous 0-1023 count. SIB2 reception
was confirmed with the earlier 2-frame waveform after the generator correction
below; continuous over-the-air SFN progression has not been validated. Retriggers
on `EGT1` restart the sequence at SFN 0. If `EGT1` is driven by 1 PPS, each second
holds 16 complete 60 ms sequences plus 40 ms (SFN 0-3), so the SFN jumps from 3 to 0
at each trigger and SIB4 is sent 16 times per second. A 10-frame sequence would
divide 1 s evenly.

Each payload gets its own native list in `/var/user`, named from a hash of its bits:
`SIB1_ad6e73b4.dm_iqd`, `SIB2_657c1b76.dm_iqd` and `SIB4_ae1cd71d.dm_iqd`. A missing
list is created, a list
with identical bits is reused, and a list with different or unreadable content is
rewritten. No other file is touched. As in the other scripts, baseband is off while
the data source changes, `DSCH:DATA DLISt` is sent before the filename, and the
filename is assigned without the `.dm_iqd` extension.

```powershell
python configure_sib1_sib2_sib4_SCS15kHz_CBW10MHz_SSref884p55MHz.py --dry-run
python configure_sib1_sib2_sib4_SCS15kHz_CBW10MHz_SSref884p55MHz.py
python configure_sib1_sib2_sib4_SCS15kHz_CBW10MHz_SSref884p55MHz.py --ip 172.16.40.123
```

`--dry-run` prints the derived values, every SCPI command, and the data-list steps
without connecting. A real run requires an SMW200A with SMW-K144 and firmware
>= 4.70.026.51, presets the NR5G application on path A (back up the instrument
configuration first), checks the error queue after every write, reads back the key
settings, and only then enables I/Q and RF. RF and Mod are left ON after successful
verification; `--rf-on` is accepted for compatibility but is not needed. A failure
attempts to switch RF and I/Q off and exits with code 1. The log is
`smw_sib1_sib2_15khz_884p55.log` beside the script.

To reuse the script for another cell, edit the constants at the top. The script does
not decode ASN.1, so the SSB RB and subcarrier offsets, CORESET Zero, Search Space
Zero, and Type-A position must be taken from the new SIB1.

Status and limits:

- The 6-frame (60 ms) waveform was configured on the SMW200A without SCPI errors.
  Readbacks: `SEQLen 6`, `NUSer 3` (so three users are accepted without SMW-K148),
  SIB4 DCI RIV 432 with an explicit 10-PRB PDSCH at BWP offset 1, and data list
  `SIB4_ae1cd71d`. The user confirmed receiver detection of SIB1, SIB2 and SIB4
  from this configuration. An initial receiver attempt on the same configuration
  did not detect SIB2 or SIB4; the generator was not reconfigured in between.
- The following readback and export results are from the 2-frame SIB1/SIB2 version.
- The manual-scheduling correction was applied to the SMW200A on firmware
  5.50.042.88. Readbacks verified all six PDSCH allocations, TBS 928/192 bits,
  physical capacities 2112/384 bits, unchanged payload data lists and DCI values,
  and no allocation conflicts or extra allocations. RF and Mod were restored ON;
  frequency, power and trigger settings were preserved.
- The SMW's generated `.allocation` export matched both original SIB1 frame/BWP
  exports exactly. All four SIB2 allocations exported two PRBs at BWP offset 1
  within a 52-RB BWP at CRB 0, with DMRS reference `RPA` (Point A), ID 48,
  `n_SCID = 0`, port 1000 and MCS 7.
- These are generator allocation/coding checks, not sample-level decoding. The
  downloaded waveform contains a protected `WWAVEFORM` block, so its IQ samples
  were not decoded locally. The user subsequently confirmed successful SIB2
  reception with the corrected live configuration.
- The `SSB:DFReq?` readback must be -450 kHz. A different value stops the run with RF
  off. The MIB `SCOFfset?` readback (k_SSB 6) only warns.
- `--beam-index` other than 0 moves the SSB mask and the SIB1 monitoring slots, but the
  SIB1's `ssb-PositionsInBurst` advertises only SSB 0. The script prints a warning.
- The payloads are used as given, without padding or ASN.1 regeneration. UE camping
  has not been verified.
