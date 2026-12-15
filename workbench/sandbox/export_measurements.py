"""Flat, explicit CSV records for every measured live-chart input."""


def cycle_export_rows(analysis):
    if not analysis:return []
    rows=[dict(record='metadata',stage='cycle_definition',method_version=analysis.get('method_version'),
               directed=analysis.get('directed'),financial_events_available=analysis.get('financial_events_available'),
               normalization='cycles / (nodes + temporal interactions)' if analysis.get('method_version')==3 else 'cycles / (nodes + unique edges)',amount_unit='raw supplied amount; decimal scaling unverified')]
    for concept,report in analysis.get('reports',{}).items():
        rows.append(dict(record='measurement',stage='cycle_summary',concept=concept,value=report['value'],
                         truncated=report['truncated'],window_basis=report.get('window_basis'),
                         protocol=report.get('protocol','legacy_v2'),semantics=report.get('semantics'),max_length=report['max_length'],max_span=report['max_span'],
                         window_seconds=report.get('window_seconds'),stride_seconds=report.get('stride_seconds'),
                         observed_start=(report.get('observation_range') or (None,None))[0],observed_end=(report.get('observation_range') or (None,None))[1]))
        for index,panel in enumerate(report['panels']):
            interval=panel.get('time_range') or (None,None)
            coverage=None
            observed=report.get('observation_range')
            if observed and interval[0] is not None and interval[1]>interval[0]:coverage=max(0,min(interval[1],observed[1])-max(interval[0],observed[0]))/(interval[1]-interval[0])
            rows.append(dict(record='measurement',stage='cycle_panel',observed_fraction=coverage,concept=concept,panel_index=index,
                time_start=interval[0],time_end=interval[1],count=panel['count'],normalized=panel['normalized'],truncated=panel['truncated']))
            for length,count in panel['lengths'].items():
                rows.append(dict(record='measurement',stage='cycle_length',concept=concept,panel_index=index,length=int(length),count=count))
            for witness in panel['witnesses']:
                rows.append(dict(record='measurement',stage='cycle_witness',concept=concept,panel_index=index,
                    nodes=' -> '.join(map(str,witness['nodes']+[witness['nodes'][0]])),
                    timestamps=' < '.join(map(str,witness['timestamps'])),duration=witness['duration']))
    for stage,key in [('cycle_timeline','timeline'),('account_flows','accounts')]:
        rows.extend(dict(record='measurement',stage=stage,**item) for item in analysis.get(key,[]))
    for effect in analysis.get('effects',[]):
        for metric,values in effect['cycle_metrics'].items():
            common=dict(record='measurement',stage='cycle_intervention',concept=effect['concept'],direction=effect['direction'],
                valid_for_analysis=effect['valid'],target_metric=metric,edited_edges=effect['edited_edges'],
                edited_events=effect.get('edited_events'),event_edit_ratio=effect.get('event_edit_ratio'),intervention=effect.get('intervention'),edge_edit_ratio=effect['edge_edit_ratio'],density_change=effect['density_change'],prediction_change=effect['prediction_change'])
            rows.append(dict(common,**{k:v for k,v in values.items() if k!='after_panels'}))
            for index,panel in enumerate(values.get('after_panels',[])):
                interval=panel.get('time_range') or (None,None)
                rows.append(dict(common,stage='cycle_counterfactual_panel',panel_index=index,time_start=interval[0],time_end=interval[1],
                                 count=panel['count'],normalized=panel['normalized'],truncated=panel['truncated']))
    return rows


def additional_measurements(result):
    rows=cycle_export_rows(result.get('cycle_analysis'))
    trained=result.get('learned_model')
    if trained:
        rows.append(dict(record='metadata',stage='trained_protocol',architecture=trained['architecture'],score_definition=trained['output'],source_sha256=trained['source_sha256'],history_events=trained['training']['observed_events_before_forecast'],withheld_events=trained['training']['withheld_events'],negative_sampling=trained['training']['negative_sampling'],checkpoint_sha256=trained['checkpoint_sha256'],forecast_origin=trained['forecast_origin'],forecast_end=trained['forecast_end'],queries=trained['queries']))
        rows.extend(dict(record='measurement',stage='model_coefficients',**item) for item in trained['coefficients'])
        rows.extend(dict(record='measurement',stage='model_evaluation',model=key,**value) for key,value in dict(learned=trained['evaluation']['test'],**({'without_path_features':trained['evaluation']['without_path_features']} if 'without_path_features' in trained['evaluation'] else {}),**trained['evaluation']['baselines']).items())
    for model in result.get('compared_learned_models',[]):
        rows.append(dict(record='metadata',stage='compared_checkpoint',model=model['model'],architecture=model['report']['architecture'],checkpoint_sha256=model['report']['checkpoint_sha256']))
    analyses=result.get('analyses') or {}
    for curve in (analyses.get('deletion_faithfulness') or {}).get('curves',[]):
        rows.extend(dict(record='measurement',stage='group_deletion_faithfulness',order=curve['order'],**r) for r in curve['rows'])
    paper=analyses.get('paper_evaluation') or {}
    response=paper.get('response') or {}
    if response:rows.append(dict(record='metadata',stage='intensity_holdout_response',method=response.get('method'),mae=response.get('mae'),rmse=response.get('rmse'),available=response.get('available')))
    rows.extend(dict(record='measurement',stage='intensity_holdout_response',**r) for r in response.get('tests',[]))
    for model in paper.get('sparsity_by_model',[]):
        for group in model['report']['groups']:
            rows.extend(dict(record='measurement',stage='compared_model_gummadi_sparsity',model=model['model'],delta_mode=group['delta_mode'],concepts=group['concepts'],**r) for r in group.get('gummadi_curve',[]))
    for group in (paper.get('sparsity') or {}).get('groups',[]):
        rows.extend(dict(record='measurement',stage='gummadi_raw_threshold_sparsity',delta_mode=group['delta_mode'],concepts=group['concepts'],**r) for r in group.get('gummadi_curve',[]))
        rows.extend(dict(record='measurement',stage='threshold_sparsity',delta_mode=group['delta_mode'],concepts=group['concepts'],**r) for r in group['curve'])
    if trained:
        rows.extend(dict(record='measurement',stage='offline_training_seeds',seed=r['seed'],epochs=r['epochs'],validation_ap=r['validation']['average_precision'],**r['test']) for r in trained.get('training_seeds',[]))
    for stage,key in [('node_occlusion','nodes'),('edge_occlusion','edges')]:
        rows.extend(dict(record='measurement',stage=stage,**r) for r in (analyses.get(key) or {}).get('rows',[]))
    rows.extend(dict(record='measurement',stage='edge_time_occlusion',**r) for r in analyses.get('edge_time',[]))
    rows.extend(dict(record='measurement',stage='original_trajectory',**r) for r in result.get('trajectory',[]))
    for comparison in result.get('comparisons',[]):
        rows.extend(dict(record='measurement',stage='transformed_trajectory',concept=comparison['concept'],direction=comparison['direction'],
                         valid_for_analysis=comparison['valid_for_analysis'],**r) for r in comparison.get('trajectory',[]))
    guided=result.get('guided') or {}
    rows.extend(dict(record='measurement',stage='matched_pair',**r) for r in (guided.get('matched') or {}).get('pairs',[]))
    structure=guided.get('structure') or {}
    for direction,info in structure.get('directions',{}).items():
        rows.extend(dict(record='measurement',stage='community_flows',direction=direction,directed=info.get('directed',False),**r)
                    for r in info.get('community_counts',[]))
    return rows
