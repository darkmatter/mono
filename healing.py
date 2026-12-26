"""Fit letters to what stands beside them. Every advance stays the same.

A cell is tight for m and w and leaves i and l room to spare. Where they meet,
the wide letter is drawn wider, into the cell of the narrow one, which makes
way. Monaspace calls this texture healing. The fitter draws the forms and names
them after the edges of the cell that moved: .left, .right and .both.

Where no wide letter takes that room, it leaves a hole in the word. There the
narrow letters keep their form and move closer to the others.
"""

import unicodedata
from bisect import bisect

import fontTools.merge.layout  # noqa: F401 - adds mapLookups to the layout tables
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.ttLib import TTFont

# Punctuation with room to spare for a wide letter beside it. It stays where it
# is, so that it lines up from one row to the next.
ROOMY = ".,:;'`!|·‘’‚‛"
RULES = """
@before = [@narrow @roomy];
@after = [@narrow @roomy @space];
@reach_left = [@wide_left @wide_both];
@reach_right = [@wide_right @wide_both];
feature calt {
  lookup take {
    lookupflag IgnoreMarks;
    # Two of them side by side, as in "mm", take room together or not at all.
    sub @before @wide' @after by @wide_both;
    sub @before @wide' @wide @after by @wide_left;
    ignore sub @before @wide' @wide;
    sub @before @wide' by @wide_left;
    # A space lends room between words. Elsewhere it often leads up to a column,
    # as in lists and comments, and there the rows should line up.
    sub @word @space @wide' @after by @wide_both;
    sub @word @space @wide' @wide @after by @wide_left;
    ignore sub @word @space @wide' @wide;
    sub @word @space @wide' by @wide_left;
    ignore sub @wide @wide' @after;
    sub @wide' @after by @wide_right;
  } take;
  lookup lend {
    lookupflag IgnoreMarks;
    sub @reach_right @narrow' @reach_left by @narrow_both;
    sub @reach_right @narrow' by @narrow_left;
    sub @narrow' @reach_left by @narrow_right;
  } lend;
} calt;
"""

# How far narrow letters move, in cells: at the ends of a word, and inside it.
AT_ENDS, INSIDE = 1 / 15, 1 / 30
MOVES = """
@any_narrow = [@narrow @narrow_left @narrow_right @narrow_both];
feature calt {
  lookup close_up {
    lookupflag IgnoreMarks;
    # Inside a word the stems keep their rhythm. Of a row of narrow letters only
    # the outer two move, towards each other. The hole beside r is on its right,
    # so it stays when it comes last.
    ignore pos @any_narrow @small' @any_narrow;
    ignore pos @any_narrow @r' @letter;
    pos @any_narrow @small' lookup left @letter;
    pos @letter @small' lookup right @any_narrow;
    ignore pos @letter @small' @letter;
    pos @letter @small' lookup far_left;
    # The hook of f needs room before a tall letter or a digit.
    pos @f' lookup right @tall;
    pos @small' lookup far_right @letter;
  } close_up;
} calt;
"""


def add_healing(font, fitter):
    """Let wide letters take room from what is beside them."""
    classes = letter_classes(font, fitter)
    cmap, order = font.getBestCmap(), font.getGlyphOrder()
    signs = {cmap[ord(c)] for c in ROOMY}
    classes["roomy"] = [name for name in order if name.partition(".")[0] in signs]
    classes["space"] = [cmap[cp] for cp in cmap if unicodedata.category(chr(cp)) == "Zs"]
    # A space lends room once: not if the letter before it has taken it.
    taken = {*classes["wide_right"], *classes["wide_both"]}
    classes["word"] = [name for name in classes["letter"] if name not in taken]
    add_feature(font, "GSUB", classes, RULES)


def add_moves(font, fitter, cell):
    """Let narrow letters close up to the others in their word.

    The moves follow the cell, so every master gets its own. They are part of calt,
    like the healing, so that one switch turns off both.
    """
    classes = letter_classes(font, fitter)
    char = {fitter.swap.get(name, name): unicodedata.normalize("NFD", fitter.char(name))[:1]
            for name in fitter.forms}
    classes["small"] = [name for name in classes["narrow"] if char[name].islower()]
    classes["r"] = [name for name in classes["small"] if char[name] in "rг"]
    classes["f"] = [name for name in classes["small"] if char[name] in "fſ"]
    classes["tall"] = [name for name, c in char.items()
                       if c.isupper() or c.isdigit() or c and c in "bhkl"]
    steps = {"left": -INSIDE, "right": INSIDE, "far_left": -AT_ENDS, "far_right": AT_ENDS}
    add_feature(font, "GPOS", classes, "".join(
        f"lookup {name} {{ pos @small <{round(step * cell)} 0 0 0>; }} {name};\n"
        for name, step in steps.items()) + MOVES)


def letter_classes(font, fitter):
    """What trades room, by group and form, and all letters and digits, as {class: glyphs}."""
    classes = {}
    for name, forms in fitter.forms.items():
        for form in forms if fitter.groups[name] else ():
            members = classes.setdefault(fitter.groups[name] + form.replace(".", "_"), [])
            members.append(fitter.swap.get(name, name) + form)
    kinds = {name: unicodedata.category(chr(cp))[0] for cp, name in font.getBestCmap().items()}
    classes["letter"] = [name for name in font.getGlyphOrder()
                         if kinds.get(name.partition(".")[0], "") in ("L", "N")]
    return classes


def add_feature(font, tag, classes, rules):
    """Add a feature, given in feature code, to the GSUB or GPOS table."""
    draft = TTFont()
    draft.setGlyphOrder(font.getGlyphOrder())
    addOpenTypeFeaturesFromString(draft, "".join(
        f"@{name} = [{' '.join(members)}];\n" for name, members in classes.items()) + rules)
    new, table = draft[tag].table, font[tag].table
    # Forms are chosen last. Moves come first, before accents are put on their
    # letters: CoreText leaves an accent behind if its letter moves later.
    first, then = (new, table) if tag == "GPOS" else (table, new)
    moved = {i: i + len(first.LookupList.Lookup) for i in range(len(then.LookupList.Lookup))}
    then.LookupList.mapLookups(moved)
    then.FeatureList.mapLookups(moved)
    table.LookupList.Lookup = first.LookupList.Lookup + then.LookupList.Lookup
    records = table.FeatureList.FeatureRecord
    record, = new.FeatureList.FeatureRecord
    at = bisect([r.FeatureTag for r in records], record.FeatureTag)
    records.insert(at, record)
    for script in table.ScriptList.ScriptRecord:
        languages = [r.LangSys for r in script.Script.LangSysRecord]
        for system in filter(None, [script.Script.DefaultLangSys, *languages]):
            system.FeatureIndex = sorted([at, *(i + (i >= at) for i in system.FeatureIndex)])
