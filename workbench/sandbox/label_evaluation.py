"""Private, post-hoc expert-label evaluation of actually measured occlusions.

Unlabelled entities are never negatives. This is association with supplied labels,
not proof of manipulation, causality, or population-wide detection performance.
"""
import csv
import hashlib
import io
import json
import math
from collections import defaultdict

FIELDS = ['unit', 'source', 'target', 'snapshot', 'label', 'evidence', 'request_hash', 'source_sha256']


def candidates(result):
    """Only measured entities can be scored; preserve their full identity."""
    directed = result['graph']['directed']
    def key(unit, u, v='', snapshot=''):
        u, v = str(u), str(v)
        if unit != 'node' and not directed:
            u, v = sorted((u, v))
        return unit, u, v, str(snapshot)
    values = {}
    analyses = result.get('analyses') or {}
    for unit, rows in [('node', (analyses.get('nodes') or {}).get('rows', [])),
                       ('edge', (analyses.get('edges') or {}).get('rows', [])),
                       ('edge_time', analyses.get('edge_time', []))]:
        for row in rows:
            if unit == 'edge_time' and not row.get('present'):
                continue
            impact = row.get('impact')
            if not isinstance(impact, (int, float)) or not math.isfinite(impact):
                continue
            identity = key(unit, row['node'] if unit == 'node' else row['u'],
                           '' if unit == 'node' else row['v'], row['snapshot'] if unit == 'edge_time' else '')
            values[identity] = abs(impact)
    return values, key


def context(result):
    return dict(dataset=result['spec']['dataset'], directed=result['graph']['directed'],
                request_hash=result.get('request_hash'), source_sha256=(result.get('meta') or {}).get('source_sha256'))


def template(result):
    output = io.StringIO(newline='')
    writer = csv.writer(output)
    writer.writerow(FIELDS)
    for identity in sorted(candidates(result)[0]):
        writer.writerow([*identity, '', '', result.get('request_hash') or '', (result.get('meta') or {}).get('source_sha256') or ''])
    return output.getvalue()


def ranking_metrics(labels, scores, ranking):
    reports = []
    for unit in ('node', 'edge', 'edge_time'):
        rows = [r for r in labels if r['unit'] == unit]
        if not rows:
            continue
        total = sum(k[0] == unit for k in scores)
        positives = sum(r['label'] for r in rows)
        groups = defaultdict(list)
        for row in rows:
            groups[row['score']].append(row['label'])
        tp = fp = 0
        ap = 0.0
        # Threshold-group AP and ROC integrate tied scores without arbitrary ID ordering.
        roc, previous_tpr, previous_fpr = 0.0, 0.0, 0.0
        negatives = len(rows) - positives
        for score in sorted(groups, reverse=True):
            group = groups[score]
            new_tp = sum(group)
            tp += new_tp
            fp += len(group) - new_tp
            if positives:
                ap += new_tp / positives * tp / (tp + fp)
            if positives and negatives:
                tpr, fpr = tp / positives, fp / negatives
                roc += (fpr - previous_fpr) * (previous_tpr + tpr) / 2
                previous_tpr, previous_fpr = tpr, fpr
        reports.append(dict(ranking=ranking,unit=unit, labelled=len(rows), positives=positives, negatives=negatives,
                            measured=total, labelled_measured_fraction=len(rows)/total,
                            average_precision=ap if positives and negatives else None,
                            roc_auc=roc if positives and negatives else None,
                            undefined_reason=None if positives and negatives else 'Both positive and negative expert labels are required.',
                            positive_prevalence=positives/len(rows)))
    return reports


def evaluate(result, text):
    if len(text.encode('utf-8')) > 60000:
        raise ValueError('Label CSV must be at most 60,000 UTF-8 bytes.')
    reader = csv.DictReader(io.StringIO(text.lstrip('\ufeff'), newline=''))
    if reader.fieldnames != FIELDS:
        raise ValueError('Use the downloaded template: columns must be ' + ', '.join(FIELDS) + '.')
    scores, key = candidates(result)
    seen, labels, blank = set(), [], 0
    for number, row in enumerate(reader, 2):
        if number > 2001:
            raise ValueError('At most 2,000 label rows are allowed.')
        if None in row or any(v is None for v in row.values()):
            raise ValueError(f'Row {number}: invalid column count.')
        row = {k: v.strip() for k, v in row.items()}
        if row['request_hash'] != (result.get('request_hash') or '') or row['source_sha256'] != ((result.get('meta') or {}).get('source_sha256') or ''):
            raise ValueError(f'Row {number}: template source/configuration hash does not match this experiment.')
        unit = row['unit']
        if unit not in ('node', 'edge', 'edge_time'):
            raise ValueError(f'Row {number}: unknown entity unit.')
        if unit == 'node' and row['target'] or unit != 'edge_time' and row['snapshot']:
            raise ValueError(f'Row {number}: target/snapshot does not match the entity unit.')
        identity = key(unit, row['source'], row['target'], row['snapshot'])
        if identity not in scores:
            raise ValueError(f'Row {number}: entity was not measured in this experiment; use its own template.')
        if identity in seen:
            raise ValueError(f'Row {number}: duplicate entity, including reversed undirected edges.')
        seen.add(identity)
        if row['label'] == '':
            blank += 1
            continue
        if row['label'] not in ('0', '1'):
            raise ValueError(f'Row {number}: label must be 0, 1, or blank (unknown).')
        if not row['evidence'] or len(row['evidence']) > 2000:
            raise ValueError(f'Row {number}: each label needs an evidence reference (at most 2,000 characters).')
        labels.append(dict(unit=unit, source=identity[1], target=identity[2], snapshot=identity[3],
                           label=int(row['label']), evidence=row['evidence'], score=scores[identity]))
    if not labels:
        raise ValueError('No real labels supplied. Blank labels remain unknown; no metrics were computed.')
    reports = ranking_metrics(labels, scores, 'absolute_model_occlusion')
    regions=(result.get('cycle_analysis') or {}).get('cycle_regions') or {}
    region_scores={}
    if regions and not regions.get('truncated'):
        for row in regions.get('nodes',[]):region_scores[key('node',row['node'])]=row['count']
        for row in regions.get('edges',[]):region_scores[key('edge',row['u'],row['v'])]=row['count']
        region_scores={k:v for k,v in region_scores.items() if k in scores}
        region_labels=[]
        for row in labels:
            identity=key(row['unit'],row['source'],row['target'],row['snapshot'])
            if identity in region_scores:region_labels.append(dict(row,score=region_scores[identity]))
        reports.extend(ranking_metrics(region_labels,region_scores,'projection_cycle_participation'))
    payload = dict(schema_version=1, context=context(result),
                   annotation_sha256=hashlib.sha256(text.encode('utf-8')).hexdigest(),
                   unknown_rows=blank, labelled_rows=labels, evaluations=reports,cycle_region_evaluation=dict(available=any(r['ranking']=='projection_cycle_participation' for r in reports),truncated=regions.get('truncated'),method=regions.get('kind'),max_length=regions.get('max_length')),
                   method='Separate rankings: absolute measured model occlusion, and complete bounded-length projection cycle participation where available. Threshold-group AP and tie-aware ROC AUC.',
                   limitations=['Private user-supplied labels; evidence references are not independently verified.',
                                'Metrics cover labelled, measured entities only. Unlabelled entities are excluded.',
                                'Occlusions use a bounded subset; this is not full-dataset or individual-transaction detection accuracy.',
                                'Post-hoc association does not establish causal effects or prove market manipulation.'])
    payload['evaluation_sha256'] = hashlib.sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()
    return payload
