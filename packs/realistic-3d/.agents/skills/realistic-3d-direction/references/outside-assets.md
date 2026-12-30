# Find an asset and let it in

Making a model is the most expensive way to get one, and generating it is the least predictable. Search
first, in the order below, and stop at the first step that gives an asset which passes the entry check.

## Order of search

1. **The project's own library.** Read its data file, not your memory. A new colour, age, or number plate
   of an existing model is not a new model.
2. **A finished asset with a clear license.** Best for things that are the same everywhere: chairs, gas
   bottles, tools, plants, and for local things that somebody else already studied.
3. **Parts you have, put together.** One shop front, three signs, two awnings, and four ages of paint give
   more variety than ten downloads that do not match.
4. **Built from numbers.** Anything that moves, must fit a rider, or exists in many versions.
5. **Generated from a picture.** Last, for one-off props nobody touches. It costs credits, its rights follow
   the service's terms, and its shape needs the same clean-up as a scan. Ask before spending.

Count situations, not models. "80 buildings" says nothing; "one minute on a kampung road without two equal
fronts in view" can be tested, and it shows which asset is missing.

## Sources, checked on 30 December 2026

Read the terms again before using one of them. Terms, owners, and prices change.

| Source | What it gives | Terms that decide | Verdict |
| --- | --- | --- | --- |
| [Poly Haven](https://polyhaven.com/our-api) | Scanned models, skies, surfaces; few city objects | CC0. The live service asks for your own User-Agent and a mention | First choice for skies, trees, surfaces |
| [ambientCG](https://docs.ambientcg.com/license) | Surfaces, skies | CC0, passing on the files included | First choice for surfaces |
| [Asia 3D Assets](https://github.com/PandhuWibowo/asia-3d-assets) | Indonesian streets: food stalls, carts, shops, houses, poles, plants, worn roads | CC BY 4.0, invented brands | Best find for Indonesian scenes. Credit "Asia 3D Assets" by PandhuWibowo |
| [Microsoft Rocketbox](https://github.com/microsoft/Microsoft-Rocketbox) | 115 people with skeletons and movements | MIT | Good base for riders and passers-by; change the faces |
| [Kenney](https://kenney.nl/support) | Simple stylised models | CC0 | Grey blocks and collision shapes; too plain for a realistic view |
| [Quaternius](https://quaternius.com) | Simple stylised models with movements | Older packs are CC0; reviews from late 2026 name new terms of the site | The same use; read the license text inside each pack |
| [3D Valley](https://3dvalley.com/terms) | About 15,000 models with an MCP server | CC0 for each asset, but the terms forbid copying the collection and building another library, data set, or service from it | One asset for one scene. Never the stock of a central library |
| [Sketchfab](https://sketchfab.com/developers/download-api) | Very many models of mixed quality | License per model, login needed. Sold in August 2026 | Filter by license, keep a copy of the page |
| [Mixamo](https://helpx.adobe.com/creative-cloud/faq/mixamo-faq.html) | Movements for people | Free inside a product; the raw files may not be passed on | A web game serves its files openly: ask Adobe first |
| Collections of simple city models, such as JadeRealms | Repackaged Kenney and Quaternius | CC0 | The number is large, the detail is not: about 180 triangles per model |
| Marketplaces: Fab, CGTrader, BlenderKit | Paid and free models | Per item; "editorial" models are not for a commercial game | Buy when one good model saves two days, after the user approved the price |

A picture-to-3D model is software with a license of its own.
[Hunyuan3D-2](https://github.com/Tencent-Hunyuan/Hunyuan3D-2/blob/main/LICENSE) excludes the European Union,
the United Kingdom, and South Korea, results included, so its models do not belong in a game that is sold
worldwide.

## Four traps

- **"Free" is a price, not a permission.** NC forbids a game with advertisements, ND forbids levels of detail.
- **A free asset is not a free collection.** The license covers the model, the terms cover the site. Read both,
  and never automate a mass download because a script can.
- **A brand in the picture.** The model may be free while the logo on it is not. One changed letter does not
  help; replace the whole sign with an invented one.
- **Raw files in a web game.** Anyone can download what the browser downloads. A license that forbids passing
  on the source file does not fit.

## Entry check

Do this for one asset before fetching a second one from the same source.

1. **Register it** with author, address, license, and the version or commit. See
   [asset-rights.md](asset-rights.md).
2. **Open the file.** Run the Khronos validator (npm package `gltf-validator`, works offline). Then read
   metres, up axis, front, origin, triangles, draw calls, and picture sizes. Rename the parts that code will
   change, and merge materials that only differ in colour.
3. **Look at it in the engine** from 2 metres and from the distance where it will stand. Write down where it
   convinces: "near" or "background". A clean plain wall may stand 20 metres away and nowhere closer.
4. **Give it three levels**, then compare neighbouring levels at the distance where they change
   (`realistic-3d-build`, [game-assets.md](../../realistic-3d-build/references/game-assets.md)). Do this also
   when the maker supplies levels: 16 of 60 changes in 30 good models altered their colours.
5. **Add it to the data file** with license, source, and a hash per file, and run `library_check.py` of
   `realistic-3d-verification`.

## Common mistakes

| Mistake | Instead |
| --- | --- |
| Downloading hundreds of models "for later" | Fetch what the next scene needs |
| Choosing by the preview picture | Open it in the engine, under the game's light |
| Mixing a scan, a stylised model, and a generated one in one view | One level of realism per scene |
| A server for something a download and a script can do | Keep the script; it can be repeated and reviewed |
| Trusting a summary of a license, this table included | The license text of that file, with the date |

**Evidence.** Run for this guide: 30 models of Asia 3D Assets went through the entry check into a game library,
whose 628 files have no error in the Khronos validator.
The linked pages were read on 30 December 2026; the terms of Quaternius, Fab, CGTrader, and BlenderKit come
from other sites. NOT RUN: the MCP server of 3D Valley, any marketplace, and any picture-to-3D model.
