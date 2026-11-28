"""Transplant FiraCode's contextual ligatures into the matching Plex Mono italic."""

from __future__ import annotations

import copy
from collections.abc import Iterator
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables


def _lookup_nodes(lookup) -> Iterator[object]:
    # Glyph names can occur in mapping keys as well as rule/coverage values.
    pending = [lookup]
    seen = set()
    while pending:
        node = pending.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(node, dict):
            pending.extend(node)
            pending.extend(node.values())
        elif isinstance(node, (list, tuple)):
            pending.extend(node)
        else:
            yield node
            if hasattr(node, "__dict__"):
                pending.extend(vars(node).values())


def _sort_coverages(lookup, gid_of) -> None:
    # Single and multiple substitutions compile their maps in target glyph order.
    if lookup.LookupType in (1, 2):
        return
    if lookup.LookupType != 6:
        raise ValueError(f"Unexpected FiraCode calt lookup type: {lookup.LookupType}")
    for subtable in lookup.SubTable:
        if subtable.Format == 1:
            # Format 1 rule sets must follow the matching coverage glyphs.
            pairs = sorted(
                zip(subtable.Coverage.glyphs, subtable.ChainSubRuleSet, strict=True),
                key=lambda pair: gid_of(pair[0]),
            )
            subtable.Coverage.glyphs = [glyph for glyph, _ in pairs]
            subtable.ChainSubRuleSet = [rules for _, rules in pairs]
        elif subtable.Format == 2:
            subtable.Coverage.glyphs.sort(key=gid_of)
        elif subtable.Format == 3:
            for coverage in (
                *subtable.BacktrackCoverage,
                *subtable.InputCoverage,
                *subtable.LookAheadCoverage,
            ):
                coverage.glyphs.sort(key=gid_of)
        else:
            raise ValueError(f"Unexpected chained substitution format: {subtable.Format}")


def _nested_records(lookup) -> Iterator[otTables.SubstLookupRecord]:
    return (node for node in _lookup_nodes(lookup) if isinstance(node, otTables.SubstLookupRecord))


def graft_ligatures(target: TTFont, donor_path: Path) -> tuple[int, int]:
    """Copy calt and its dependencies after the target has been scaled to donor UPM."""
    with TTFont(donor_path) as donor:
        donor_names = set(donor.getGlyphOrder())
        donor_gsub = donor["GSUB"].table
        donor_lookups = donor_gsub.LookupList.Lookup

        top_level = {
            i
            for fr in donor_gsub.FeatureList.FeatureRecord
            if fr.FeatureTag == "calt"
            for i in fr.Feature.LookupListIndex
        }
        all_indices = set()
        pending = list(top_level)
        while pending:
            index = pending.pop()
            if index not in all_indices:
                all_indices.add(index)
                pending.extend(
                    record.LookupListIndex for record in _nested_records(donor_lookups[index])
                )

        ordered = sorted(all_indices)
        lookups = [copy.deepcopy(donor_lookups[i]) for i in ordered]
        refs = {
            node
            for lookup in lookups
            for node in _lookup_nodes(lookup)
            if isinstance(node, str) and node in donor_names
        }

        # Shared glyph names keep their italic outlines; new ligature glyphs stay upright.
        target_names = set(target.getGlyphOrder())
        target_glyf, donor_glyf = target["glyf"], donor["glyf"]
        target_hmtx, donor_hmtx = target["hmtx"], donor["hmtx"]
        appended = 0
        for name in donor.getGlyphOrder():
            if name not in refs or name in target_names:
                continue
            target_glyf[name] = copy.deepcopy(donor_glyf[name])
            target_hmtx[name] = donor_hmtx[name]
            appended += 1

    # The reverse map may be cached from before we appended glyphs.
    gid_of = target.getReverseGlyphMap(rebuild=True).__getitem__
    target_gsub = target["GSUB"].table
    lookup_list = target_gsub.LookupList.Lookup
    base = len(lookup_list)
    remap = {old: base + pos for pos, old in enumerate(ordered)}
    for lookup in lookups:
        _sort_coverages(lookup, gid_of)
        for record in _nested_records(lookup):
            record.LookupListIndex = remap[record.LookupListIndex]
    lookup_list.extend(lookups)
    target_gsub.LookupList.LookupCount = len(lookup_list)

    feature = otTables.Feature()
    feature.FeatureParams = None
    feature.LookupListIndex = [remap[i] for i in sorted(top_level)]
    feature.LookupCount = len(feature.LookupListIndex)
    record = otTables.FeatureRecord()
    record.FeatureTag = "calt"
    record.Feature = feature
    target_gsub.FeatureList.FeatureRecord.append(record)
    target_gsub.FeatureList.FeatureCount = len(target_gsub.FeatureList.FeatureRecord)
    feature_index = target_gsub.FeatureList.FeatureCount - 1
    for script_record in target_gsub.ScriptList.ScriptRecord:
        lang_systems = [script_record.Script.DefaultLangSys] + [
            lr.LangSys for lr in script_record.Script.LangSysRecord
        ]
        for lang_sys in lang_systems:
            if lang_sys is None:
                continue
            lang_sys.FeatureIndex.append(feature_index)
            lang_sys.FeatureCount = len(lang_sys.FeatureIndex)

    return appended, len(ordered)
