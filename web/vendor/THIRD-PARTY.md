# Third-party code in web/vendor

| File | What | License |
|---|---|---|
| `opensheetmusicdisplay.min.js` | [OpenSheetMusicDisplay](https://github.com/opensheetmusicdisplay/opensheetmusicdisplay) 2.3.1, the build from the npm package `opensheetmusicdisplay@2.3.1` (sha512 checked against the npm registry) | BSD-3-Clause, see `opensheetmusicdisplay.LICENSE.txt` |

The OpenSheetMusicDisplay build contains these libraries (from its `package.json`):

| Library | Version | License |
|---|---|---|
| [VexFlow](https://github.com/0xfe/vexflow) | 1.2.93 | MIT |
| [JSZip](https://github.com/Stuk/jszip) | 3.10.2 | MIT or GPL-3.0-or-later (used here under MIT) |
| [loglevel](https://github.com/pimterry/loglevel) | ^1.8.0 | MIT |
| [typescript-collections](https://github.com/basarat/typescript-collections) | ^1.3.3 | MIT |

The first line of the build refers to `opensheetmusicdisplay.min.js.LICENSE.txt`. The npm package does not
include that file, so it is not here either. The license texts of the libraries above are in their repositories.
