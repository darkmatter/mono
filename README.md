# Darkmatter Mono

[![darkmatter mono, in columns that get bolder but never wider](.github/banner.svg)](https://dm.sh/products/mono)

A variable monospace for code, cut from Inter, with optical sizes, nine weights and an adjustable width. Try it at [dm.sh/products/mono](https://dm.sh/products/mono).

## Table of Contents

- [Background](#background)
- [Install](#install)
- [Usage](#usage)
  - [Width](#width)
  - [Letters and their neighbours](#letters-and-their-neighbours)
  - [Build](#build)
- [Contributing](#contributing)
- [License](#license)

## Background

The font began by putting Inter in a fixed cell. 
 
Then, we took inspiration from some of our favorite monospaced fonts:
  - Source Code Pro
  - Anonymous Pro
  - Monaspace
  
Notable adaptations:
  
- The cell width is 1.2 times the x-height, as in the aforementioned fonts. That leaves room around the letters.
- Letters and digits take their width from a bolder weight of Inter, so regular does not look tall and skinny.
- Slabs fill the cells of `i`, `j`, `l`, `1` and `I` so you can tell them apart. `f` has a round hook and `r` a long arm instead.
- Brackets and braces are wider and a little bolder than in Inter, and dots, commas and operators are larger.
- `0` has a slash. Dots, commas and quotes are round.
- The shapes follow the text size. The cell is 0.6 em wide up to 14 px and narrows to 0.55 em at 32 px.
- All nine weights have the same cell, so bold never shifts a column.

## Install

With [Nix](https://nixos.org), this installs the font for the current user:

```sh
nix run github:darkmatter/mono
```

In a NixOS or nix-darwin configuration, add the flake's default package to `fonts.packages`. Without Nix, install the two `.ttf` files in [`fonts/`](fonts).

For the web, copy [`fonts/web/`](fonts/web) into the site without `glyphs/` and load the stylesheet:

```css
@import "./fonts/web/index.css";
```

There is one file per alphabet, and a browser downloads only what the page shows. Plain English requires ~0.3MB.

## Usage

```css
code {
  font-family: "Darkmatter Mono", monospace;
}
```

Browsers and macOS pick the optical size from the font size. Apps without optical sizes show the 14 px cut. Cell width in em depends on optical size and the width setting, never on weight.

Most of Inter's stylistic sets and character variants are there, such as `ss01` for open digits and `cv11` for a single-storey `a`. The slashed `0`, tailed `l`, `I` with serifs and round commas have no alternates. Ligatures, kerning and Inter's own contextual alternates are left out because they would break the grid.

In VS Code, set the weight with `editor.fontWeight`. Setting `wght` in `editor.fontVariations` applies to bold text too, so bold looks no bolder than regular.

### Width

The width axis (`wdth`) is a percentage of the normal cell:

| `wdth` | Cell up to 14 px | Cell at 32 px |
| --- | --- | --- |
| 75 | 0.45 em | 0.41 em |
| 100 | 0.60 em | 0.55 em |
| 125 | 0.75 em | 0.69 em |

- CSS: `font-stretch: 90%`.
- VS Code: `"editor.fontVariations": "'wdth' 90"`.
- Ghostty: `font-variation = wdth=90`, and the same for `font-variation-bold`, `font-variation-italic` and `font-variation-bold-italic`.

The named styles are the nine weights at normal width, so an app that offers nothing but named styles stays at 100.

### Letters and their neighbours

Every cell keeps its width, but how a letter sits in it depends on the letters beside it. The OpenType feature is `calt`.

`m` and `w` have to squeeze into the cell, while `i` and `l` leave room in theirs. Side by side, the wide letter takes some of that room: in `film`, the `m` is drawn wider and the `l` moves over. The idea comes from Monaspace, which calls it texture healing. `m w M W æ œ % @` take room from `i j l r t f I`, from punctuation such as `. , : '` and from the space between two words.

Where no wide letter takes that room, small `f i j l r t` close up to the rest of the word instead. The first and last letter of `ref` move in by 1/15 of the cell. Inside a word, only the two ends of a row of narrow letters move, half as far: the `f` and the `l` in `profile`.

Accented, Greek and Cyrillic letters do the same. Digits and punctuation stay put, and a wide letter takes no room from an indent or from the space after a bullet or `//`, so rows line up.

- Browsers and most macOS apps have this on by default. In CSS, `font-variant-ligatures: no-contextual` turns it off.
- VS Code: `"editor.fontLigatures": true` turns it on.
- Ghostty: `font-feature = -calt` turns it off. At the cursor, letters go back to their normal form; `font-shaping-break = no-cursor` stops that.

### Build

```sh
./build.py
```

This needs [uv](https://docs.astral.sh/uv/), which `nix develop` provides. It reads `sources/` and writes `fonts/` in about half a minute. The same sources give the same files, and CI checks that `fonts/` is up to date.

Two things in `fonts/web/` are for a page about the font:

- `metadata.json` has its names, axes and metrics.
- `glyphs/` shows every glyph, including the hundreds with no character. With its stylesheet loaded, glyph *n* maps to `U+F0000` + *n* in the `Darkmatter Mono Glyphs` family. `regular.json` and `italic.json` list each glyph's name and characters in the same order.

## Contributing

Cell and letter proportions are constants at the top of `fitter.py`; sign proportions are at the top of `signs.py`. `arches.py` draws the arms of `f` and `r`, and `healing.py` has the rules for neighbouring letters. After a change, rebuild `fonts/` and look at real code next to Source Code Pro and PT Mono, at 12 px and at large sizes.

The font's name is `FAMILY` in `build.py`. It must not contain "Inter", which is a trademark of Rasmus Andersson.

## License

[SIL Open Font License 1.1](OFL.txt). Derived from [Inter](https://github.com/rsms/inter) 4.001 by Rasmus Andersson. Box drawing, block elements and a few signs (`⌁ ☎ ♩ ♬`), which Inter lacks, come from Inter Mono 1.611 by The Inter Mono Project Authors. Not affiliated with either.
