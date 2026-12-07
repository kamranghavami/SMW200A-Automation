# SMW200A SIB1 Configuration

## Repository Contents

The root Python scripts configure SMW200A 5G NR waveforms and SIB transmission.
The [archive](archive/) directory retains earlier scripts and documentation.
Generated logs, Python caches, local environment files, and PDF manuals are
excluded from version control.

## Waveform Specifications

These are the current script defaults for the full SIB1 configuration (stage 3
for the 30 kHz scripts). Script constants and command-line options can change
these defaults. Slot and symbol indices below are zero-based.

- **10 MHz / 15 kHz:** [configure_sib1_SCS15kHz_CBW10MHz.py](configure_sib1_SCS15kHz_CBW10MHz.py).
- **30 MHz / 30 kHz:** [configure_sib1_SCS30kHz_CBW30MHz.py](configure_sib1_SCS30kHz_CBW30MHz.py).
- **100 MHz / 30 kHz:** [configure_sib1_SCS30kHz_CBW100MHz.py](configure_sib1_SCS30kHz_CBW100MHz.py).

A 3479.52 MHz variant of the 30 MHz / 30 kHz profile with selectable eight-beam mode is also
available; see [3479.52 MHz Variant](#347952-mhz-variant).
A separate 10 MHz / 15 kHz custom lab profile is described in
[3479.52 MHz 15 kHz Lab Variant](#347952-mhz-15-khz-lab-variant).

Another script,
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

## 3479.52 MHz Variant

[configure_sib1_SCS30kHz_CBW30MHz_3479p52MHz.py](configure_sib1_SCS30kHz_CBW30MHz_3479p52MHz.py)
is a separate, self-contained copy of the 30 MHz / 30 kHz script. It sets
`RF_FREQUENCY_HZ = 3_479_520_000`, updating both the RF carrier and the RF
phase-compensation reference. This is the channel frequency, not an independently
configured SSB reference frequency. The original script is unchanged.

Set the top-level `ENABLE_ALL_8_BEAMS` flag to select the SSB configuration:

- `True` (default): stage 2/3 selects `CARDeply FR1GT3` before the SSB settings,
  uses case B/L8 and mask `11111111`, enabling indices 0-7.
- `ENABLE_SSB_POWER_STEP` (default `True`, eight-beam mode only) lowers each SSB
  index by `SSB_POWER_STEP_DB` (1 dB): index 0 is 0 dB, index 1 is -1 dB,
  through index 7 at -7 dB. It writes the per-position antenna-port mapping
  `...:SSPBch0:POSition:APMap<index>:COL0:ROW0:REAL` (port 4000, row 0) as
  `10 ** (-index / 20)`, rounded to the 0.001 step, and reads back `REAL` and
  `IMAGinary` (0) before enabling RF. These eight writes are sent after all
  CORESET/DCI scheduling. On the SMW200A (firmware 5.50.042.88), this run
  (15:05-15:06 in the log) completed with all readbacks matching, no SCPI
  errors and RF on. Set it to `False` for equal SSB power.
- `False`: retains case B/L4, mask `0100` and index 1, without deployment writes.
- Stages 0/1 remain unchanged and do not enable the custom eight-beam waveform.

The SMW200A crashed twice (14:56 and 15:09 in `smw_sib1_30kHz_3479p52MHz.log`)
when the eight-beam script was re-run while the previous eight-beam setup was
still loaded and the front panel had been used in between. Both runs stopped
responding during CORESET/DCI scheduling writes
(`SUBF5...ALLoc0:CS:DCI0:CPDSch OFF`, `SUBF6...ALLoc0:CS:DCI0:USAGe SI`) and the
instrument restarted. The 15:09 run had sent no AP-map writes, so the power step
was not the cause. Eight-beam runs starting from preset, a single-beam setup or
a firmware restart (all with dialogs closed) completed. The firmware cause is
unconfirmed, but every crash happened with NR5G dialogs open on screen. With
`CLOSE_DIALOGS_WHILE_CONFIGURING` (default `True`), the script records
`DISPlay:DIALog:ID?`, sends `DISPlay:DIALog:CLOSe:ALL` before writing, and
reopens the same dialogs (without their position parts) after RF is on. A
dialog that cannot be reopened only produces a warning. The script does not
change the display update setting, so configuration changes remain visible on
screen.

At 15:54 and 15:55, two back-to-back runs started with L8 loaded and the
front-panel keys, NR5G main, Time Plan and Node dialogs open. Both completed in
39 s with no restart, no SCPI errors and RF on. All four dialogs were reopened,
and the instrument OS uptime was continuous.

`RESTART_IF_L8_LOADED` (default `False`) is a fallback: if `SSPBch0:L?` returns
`L8`, the script turns RF off, sends `SYSTem:RESTart`, waits for the session to
drop and for `SYSTem:STARtup:COMPlete?` to return `1` (up to
`RESTART_TIMEOUT_S`), then reconnects. The restart takes about 1 minute; it was
verified at 15:20 and 15:45. The power step uses Cartesian `REAL`, as in the
manual's SS/PBCH example; `MAGNitude`/`PHASe` apply to cylindrical mapping
coordinates.

For Search Space Zero 4, each beam `i` monitors slots `10 + i` and `11 + i`.
Eight-beam mode schedules the union, slots 10-18 in the first frame, with no
duplicate allocations for shared occasions. The original single-beam mode uses
slots 11/12. Both repeat every 20 ms. These are eight time-multiplexed SSB indices
on RF path A, not eight independently steered antenna outputs.

The [R&S 5G NR manual](https://www.rohde-schwarz.com/manual/rs-smw200a-5g-new-radio-user-manual_78701-559946.html)
documents that L8 depends on deployment, and AP mapping is configurable by
SSB position. RF frequency and phase-compensation frequency alone do not select
the deployment. Eight-beam mode requires firmware accepting
`FR1GT3`. Command errors stop configuration rather than silently falling back to
L4. Deployment, case, L and the mask are read back before RF is enabled.
This adds a deployment write only in eight-beam mode; back up the instrument
configuration first, especially given the earlier connection reset around a
deployment write. Offline checks do not validate firmware behavior.
Run the offline regression tests with `python -B -m unittest -v test_sib1_30khz_3479p52_beams`.

The variant writes its own `smw_sib1_30kHz_3479p52MHz.log`.
The stored n25 payload is not updated for 3479.52 MHz or the changed SSB mask.
Band-specific SSB and SIB1 parameters require separate validation
for UE camping; changing the frequency alone does not establish compatibility.

```powershell
python configure_sib1_SCS30kHz_CBW30MHz_3479p52MHz.py --dry-run
python configure_sib1_SCS30kHz_CBW30MHz_3479p52MHz.py
```

The dry run does not connect. A successful non-dry run enables RF and I/Q after
verification, matching the source script's behavior.

### SSB Case C

[configure_sib1_SCS30kHz_CBW30MHz_3479p52MHz_CaseC.py](configure_sib1_SCS30kHz_CBW30MHz_3479p52MHz_CaseC.py)
is a separate copy of the Case B script above with `SSB_CASE = "C"`. It sends
`SSPBch0:CASE C` instead of `CASE B`, reads `C` back before enabling RF, and
writes its own `smw_sib1_30kHz_3479p52MHz_caseC.log`. All other commands,
flags (`ENABLE_ALL_8_BEAMS`, `ENABLE_SSB_POWER_STEP`,
`CLOSE_DIALOGS_WHILE_CONFIGURING`, `RESTART_IF_L8_LOADED`) and readbacks are
identical; an offline test asserts that `CASE` is the only command that differs.

Per TS 38.213 4.1, both cases use 30 kHz SCS and place two SSBs per slot in
slots 0-3 (L8), but Case C starts them at symbols {2, 8} in every slot, whereas
Case B uses {4, 8} in even and {2, 6} in odd slots. The CORESET0 (symbol 0) and
SIB1 PDSCH (slots 10-18) do not overlap either pattern, so scheduling is
unchanged. Case C is the pattern normally used in band n78 (3.3-3.8 GHz).

```powershell
python configure_sib1_SCS30kHz_CBW30MHz_3479p52MHz_CaseC.py --dry-run
python configure_sib1_SCS30kHz_CBW30MHz_3479p52MHz_CaseC.py
```

### Selectable 15 / 30 kHz SCS

[configure_sib1_selectable_SCS.py](configure_sib1_selectable_SCS.py)
is a self-contained version based on the Case C script, with the 15 kHz lab
profile added. Enter the **SSB center frequency** once in MHz with
`SSB_CENTER_FREQUENCY_MHZ` (for example `3479.52` or `884.55`), rounded to
whole hertz. This is not necessarily the RF carrier center. Set
`SUBCARRIER_SPACING_KHZ` near the top to `15` or `30`:

| Selection | Bandwidth | SSB case | Monitoring slots |
| --- | --- | --- | --- |
| `30` | 30 MHz | Always C | `10 + i`, `11 + i` |
| `15` | 10 MHz | Always A | `5 + i`, `6 + i` |

Both spacings use L4 at or below a 3 GHz SSB center and L8 above 3 GHz
(L8 at 3479.52 MHz). L8 sends `CARDeply FR1GT3` before `SSPBch0:L L8` and reads the
deployment back before RF is enabled. `SINGLE_BEAM_INDEX` (default 7) applies
to both spacings and accepts 0-3 for L4 or 0-7 for L8. `ENABLE_ALL_8_BEAMS = True`
enables every position of the selected pattern. Shared monitoring slots are
scheduled once; L8 all-beam mode uses slots 5-13 at 15 kHz or 10-18 at 30 kHz.
Slots are counted across the 20 ms sequence, so 15 kHz slots 10-13 (beams 4-7)
fall in the odd frame.
The optional per-index power step, dialog handling, restart fallback, stages
0-3, stored payload handling, and RF-on-after-verification behavior are retained.

The selector updates the carrier grid, SSB/BWP spacing, MIB common SCS,
CORESET0, RB offsets, slot mapping and PSD reference bandwidth together.
At 15 kHz it uses 52 carrier RBs, Point A -4.68 MHz, CORESET Zero 7,
SSB/BWP RB offsets 16/0 and 8.64 MHz reference bandwidth. At 30 kHz the
waveform settings match the Case C source, but carrier tuning is now derived
from the requested SSB center. Stage 0 deliberately remains the
basic NR preset; stage 1 sets carrier prerequisites only, stage 2 uses PN9,
and stage 3 uses the stored SIB1.

For **every stage**, after configuring the waveform with RF and baseband off,
the script reads `CELL0:DFReq?` (cell center relative to RF) and
`SSPBch0:DFReq?` (SSB center relative to the cell center). It then sets:

- RF output frequency = requested SSB center - SSB offset - cell offset.
- Manual cell phase-compensation frequency = requested SSB center - SSB offset.

The carrier grid, RB offsets, and SIB1 payload are not changed to center the SSB.
Once baseband is generated, fresh readbacks must show RF + cell offset +
SSB offset equal to the requested center within 1 Hz, and phase compensation
must match the cell carrier, before RF is enabled. Missing/invalid readbacks,
changed offsets, or derived RF/cell frequencies outside 0-6 GHz stop the run
with RF off; there is no fallback to treating the SSB target as the RF carrier.
Dry runs print the readback-dependent calculation instead of guessing exact
carrier frequencies from preset settings.

With zero cell/SSB offsets, as in the centered 15 kHz profile, RF equals the
requested SSB center. For example, an SSB offset of -720 kHz and a zero cell
offset require RF 3480.24 MHz to place the SSB center at 3479.52 MHz.
This example illustrates the calculation, not a measured 30 kHz preset offset.

The 15 kHz L8 (Case A, `FR1GT3`) combination has only been checked offline;
it has not been run on the SMW200A. The earlier 15 kHz L8 rejection occurred
without the deployment write.

The 15 kHz selection remains a custom lab waveform, not a band-specific
n77/n78 profile. The stored n25 payload and its `offsetToPointA=18` are not
rewritten; the centered 15 kHz waveform requires 16.

```powershell
python configure_sib1_selectable_SCS.py --dry-run
```

Remove `--dry-run` only when ready to replace the instrument configuration and
enable RF after verification. Logs are separate per selected spacing:
`smw_sib1_selectable_15kHz.log` or `smw_sib1_selectable_30kHz.log`.
Offline checks: `python -B -m unittest -v test_sib1_30khz_3479p52_beams.SelectableScsTests`.

### Selectable FR2 SIB1: 120 / 240 kHz, 1-64 beams

[configure_sib1_fr2_selectable_SCS.py](configure_sib1_fr2_selectable_SCS.py)
is a standalone script that configures a 100 MHz n258 downlink lab waveform.
It contains its own instrument, tuning and SI-RNTI scheduling helpers; only
the separately installed `RsSmw` instrument driver is needed. Set `SSB_SCS_KHZ`
at the top of the script to `120` (Case D, default) or `240` (Case E) for the
**SSB spacing**, and `SSB_BEAMS` to the number of active SSB positions
(`1`-`64`). Use `--scs` and `--beams` to override them for one run.
PDCCH and PDSCH stay at 120 kHz in both cases. With one beam,
`--beam-index 0` through `63` (default `0`) selects the SSB position; with
N beams, SSB indices 0 to N-1 are enabled. These are
time-multiplexed SSBs on path A, not independently steered RF outputs.

`BEAM_POWER_STEP_DB` makes the beam powers descend in groups of
`BEAM_POWER_GROUP_SIZE` beams (`10`): the first beam of each group (SSB indices
0, 10, 20, 30, 40, 50 and 60) is at 0 dB and each following beam in the group
is one step weaker. With a 0.2 dB step, indices 9, 19, ... 59 are at -1.8 dB and
63 is at -0.6 dB. Set the step to `0` for equal power. The script applies each
step as the SSB position's antenna-port weight
(`SSPBch0:POSition:APMap<i>:COL0:ROW0:REAL` = 10^(-step x (rank mod group) / 20),
Cartesian coordinates) and reads every weight back in dB before enabling RF.
SIB1 uses the first beam and therefore stays at 0 dB. A single beam selected
with `--beam-index` is always at 0 dB.

```powershell
python .\configure_sib1_fr2_selectable_SCS.py --dry-run --scs 120 --beams 1 --beam-index 63
python .\configure_sib1_fr2_selectable_SCS.py --dry-run --scs 240 --beams 64
```

The default SSB center is **25010.4 MHz** (`--ssb-center-mhz` to change it).
Both the 100 MHz channel and the RF path must fit the selected frequency.
Dry runs do not connect. Removing `--dry-run` replaces the path A NR
configuration and, after every readback check passes, turns Mod (I/Q) and RF
on automatically, transmitting on the configured EGT1 trigger. A failed check
leaves RF and Mod off. `--rf-on` is accepted for compatibility but is no longer
needed. A live run requires `RsSmw`, SMW-K144,
compatible firmware and an RF path rated for the derived carrier frequency.

The script writes or reuses a content-named data list, verifies all **129 bytes
(1,032 bits)** including the trailing zeros, and checks the resulting PDSCH
transport block in each scheduled slot before enabling RF. It uses MIB CORESET
Zero 0 (24 RB x 2 symbols for D, 48 RB x 1 for E) and Search Space Zero 2.
SIB1 (CORESET0/PDCCH plus PDSCH) is generated only for the **first active
SSB index** *i*: its two monitoring slots are `20+i` and `21+i` in the 20 ms
sequence (TS 38.213 tables 13-8, 13-10 and 13-12). Other active SSBs have no
SIB1 in their monitoring occasions. The burst starts in half-frame 3 to keep
all SSBs clear of these PDSCHs.

Set `ENABLE_DUMMY_RES` at the top of the FR2 script to `True` to fill
unallocated resource elements with 120 kHz PN9/QPSK dummy data at 0 dB relative
power. `False` sends `DUMRes:STATe OFF` and leaves them empty. The
dummy-RE numerology is set explicitly to the carrier's only numerology,
120 kHz. Unused CORESET0 CCEs stay empty in both cases. SSB, SIB1 and their
allocations are unchanged. Dummy REs raise the average transmitted power while
the per-RE reference stays constant. The selected state is printed in the
summary and read back before RF is enabled.

The supplied SIB1 is **not re-encoded**. It advertises 66 carrier RBs at
120 kHz, `offsetToPointA=4`, and 32 SSB positions (`groupPresence=11111111`,
`inOneGroup=00001111`), not either requested waveform mask. This downlink
test does not implement the advertised TDD cell or guarantee UE camping.
Run the offline checks with `python -B -m unittest -v test_sib1_fr2`.

## 3479.52 MHz 15 kHz Lab Variant

[configure_sib1_SCS15kHz_CBW10MHz_3479p52MHz.py](configure_sib1_SCS15kHz_CBW10MHz_3479p52MHz.py)
is a separate, self-contained copy of the 15 kHz / 10 MHz script. It sets
both the RF carrier and the RF phase-compensation reference to 3479.52 MHz,
retaining 15 kHz SCS, 52 carrier RBs, PCI 400 and the original scheduling.
The source script and its 880 MHz default are unchanged.

The original script rejects frequencies above 3 GHz. This variant replaces
that check with `3 GHz < RF <= 6 GHz` and retains case A/L4 with the four-bit
SSB mask (default `1000`). An earlier L8 version was rejected by the SMW200A
(`-222 Data out of range` on `SSPBch0:L L8`): changing RF frequency does not
change the NR5G deployment, which remains at its preset value. The script does
not send `CARDeply`. For beams 0-3, L4 and L8 use the same SSB symbols.
Beam options remain 0-3, preserving monitoring slots `5 + i` and `6 + i` in
even frames. Readback checks include L4, the beam mask, and both frequency
settings. Its separate log is `smw_sib1_15khz_3479p52MHz.log`.

This is a custom lab waveform, not a band-specific n77/n78 cell configuration.
The stored n25 SIB1 payload is reused without ASN.1 changes and still advertises
`offsetToPointA=18`, whereas this centered waveform requires 16. Band and payload
compatibility must be addressed separately for UE camping.

```powershell
python configure_sib1_SCS15kHz_CBW10MHz_3479p52MHz.py --dry-run
python configure_sib1_SCS15kHz_CBW10MHz_3479p52MHz.py --dry-run --beam-index 1
python configure_sib1_SCS15kHz_CBW10MHz_3479p52MHz.py
```

Dry runs do not connect. A successful non-dry run enables RF and I/Q after
verification, matching the source script's behavior.

## Separate 15 kHz Script

`configure_sib1_SCS15kHz_CBW10MHz.py` configures a separate, self-contained 15 kHz
profile. The three profiles above and both 3479.52 MHz variants use the shared instrument file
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

The configuration scripts (including both 3479.52 MHz variants and the SIB1/SIB2/SIB4 script) require the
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

Set `ENABLE_DUMMY_TRAFFIC` at the top of the SIB1/SIB2/SIB4 script to select
dummy traffic. When `True`, the SMW fills unallocated resource elements with
15 kHz PN9/QPSK data at 0 dB relative power. The script sets the dummy-RE
numerology explicitly because its `*RST` value is 30 kHz, which this carrier
does not use. `ENABLE_DUMMY_CCES` (default `False`) additionally fills unused
CORESET0 CCEs with PN9 data; R&S's SIB1 guide sends no dummy CCEs, and SIB2/SIB4
(AL4 PDCCH) did not decode with them filled. With `ENABLE_DUMMY_TRAFFIC = False`
both fillers are explicitly disabled. SSB, SIB payloads,
their allocations and the sequence length are unchanged. This is synthetic
loading, not a decodable UE data channel; filling idle resources increases
average transmitted power while keeping the configured constant-PSD reference.
The selected state is printed in the summary and checked before RF is enabled.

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
| SIB1 (User0) | 928 bits, MCS 6, 11 PRB, RIV 480, CSS0, AL8, subframes 2, 3, 22, 23, 42, 43, 62 and 63 |
| SIB2 (User1) | 192 bits, MCS 7, 2 PRB, RIV 48, CSS0A, AL4, SI indicator 1, subframes 7, 8, 12 and 13 |
| SIB4 (User2) | 480 bits, MCS 3, 10 PRB, RIV 432, CSS0A, AL4, SI indicator 1, subframes 47, 48, 52 and 53 |
| Sequence / PBCH SFN | 8 frames (80 ms, 80 subframes), SFN 0-7 / full SFN counting is not requested |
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

The waveform repeats every 80 ms: SSB and SIB1 in frames 0, 2, 4 and 6, SIB2 in
frames 0-1 and SIB4 in frames 4-5. `SEQUENCE_FRAMES = 8` is a whole number of
20 ms SSB periods and covers SIB4's window.
This is a short test waveform, not a full implementation of the 128-frame SI
schedule advertised in SIB1. Full PBCH SFN counting is not requested: the added
`SCHeduling:SFN:STATe ON` command was rejected in the hardware runs, accompanied
by a missing-license warning. The script no longer sends that command or queries
its state. The installed options reported by `*OPT?` include SMW-K144; no
additional full-SFN feature is attempted.

With sequence-based SFN handling, the 8-frame waveform is expected to repeat
SFN 0-7 (start offset 0), rather than a continuous 0-1023 count. SIB2 reception
was confirmed with the earlier 2-frame waveform after the generator correction
below; continuous over-the-air SFN progression has not been validated. Retriggers
on `EGT1` restart the sequence at SFN 0. If `EGT1` is driven by 1 PPS, each second
holds 12 complete 80 ms sequences plus 40 ms (SFN 0-3), so the SFN jumps from 3 to 0
at each trigger and SIB4 is sent 12 times per second. A 10-frame sequence would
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

After a successful run, the script opens the 5G NR Time Plan with
`DISPlay:DIALog:OPEN "CNr5gTimeplanDlg"` (the dialog name returned by
`DISPlay:DIALog:ID?` on firmware 5.50.042.88). If the dialog does not open, the script
only prints a warning, because RF and Mod are already verified ON. The manual lists no
remote command for the Time Plan's Subframes field, and RsSmw has none, so if the Time
Plan shows fewer than 80 subframes, set Subframes to 80 on the instrument. The 8-frame
sequence allows up to 80 (10 per frame).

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
