def report_text(data):
    if data.get('partial_stats_unavailable'):return 'J3-C：時間停止でD1補助Bへ復帰。途中の再利用件数は未確定です。'
    return ('J3-C：B評価 '+f"{1000*data.get('baseline_seconds',0):.2f}ms"+
        '／許可観測構築 '+str(data.get('views_built',0))+'／観測再利用 '+str(data.get('view_cache_hits',0))+
        '／代替探索開始 '+str(data.get('alternative_launched',False))+
        '／既知勝利で省略 '+str(data.get('baseline_certified_early',False))+
        '／未知境界の事前棄却 '+str(data.get('boundary_prefiltered',0)))
