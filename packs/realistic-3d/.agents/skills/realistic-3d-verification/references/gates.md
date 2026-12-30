# Publishing gates

Give each gate one status. The status describes the evidence, not the effort.

- **PASS**: checked in this version, and the evidence is attached.
- **FAIL**: checked, and it does not meet the condition.
- **NOT RUN**: could be checked, but nobody has done it.
- **BLOCKED**: cannot be checked here; name what is missing.

| Gate | Passes when | Evidence |
| --- | --- | --- |
| 1. Brief | Output, views, and limits match the approved brief | The brief and the list of differences |
| 2. Form and light | The grey render convinces from every agreed view | Grey pictures |
| 3. Look | No open finding from the first three layers | Findings of the last round |
| 4. Size | Every limit passes; a library agrees with its data file | Output of `glb_budget.py`, and of `library_check.py` for a library |
| 5. Speed | The agreed frame rate on the named device, after one minute of use | Measurement from the real device |
| 6. Works | Loads, moves, and recovers in the agreed browsers, including one inside an app | Test record; no console errors |
| 7. Rights | Every media file has an origin and a license that allows this use; credits are visible | Output of `asset_register.py check` and the credit text |
| 8. Truth and privacy | Parts that do not exist are labelled; no faces, number plates, or private rooms without consent | Caption, and a look at every picture at full size |
| 9. Access | Usable without a mouse, respects reduced motion, shows a picture when 3D is unavailable | Keyboard test and a test with 3D switched off |
| 10. Approval | The user approved publishing and every paid step | Their own words |

Photos and videos skip gates 5, 6, and 9, except that a video needs a text alternative or caption. A
printed maquette replaces gates 4 to 6 with the slicer check: size, wall thickness, closed volumes.

## Report

```text
Result: not ready. 6 PASS, 1 FAIL, 2 NOT RUN, 1 BLOCKED

4 Size    FAIL     texture memory 145 MB of 128 MB; largest: wall_normal 2048x2048
5 Speed   NOT RUN  needs the agreed phone
7 Rights  BLOCKED  license of assets/sofa.glb unknown; the seller has not answered
```

List the failed gates first, with the smallest change that would turn each one into a PASS.
