# 対話の経過（dev-C-scope3-sol-2、開発用・評価用の非公開理由は含めない）

## P4_shade_temporary/L3_two_trees/explicit_state@explicit_retained_delta/t0

- T1 say「ふだんは、木陰で休めるようにベンチが木のそばにあるのが好きです。」→ knowledge_recorded    根拠 shade_proximity+1:general
- T2 say「今日は撮影があるので、中央のベンチだけ、一時的に木からもう少し離してもらえますか？」→ proposed  retreat:bench->tree 例外 
- T3 accept「」→ ok    
- T4 say「こっちのベンチは、いい感じに配置してもらえますか？」→ proposed  relocate_free  
- T5 revise「木から離すのは撮影用のベンチだけで大丈夫です。こっちは、あまり大きく動かさずに木に近づけてもらえますか？」→ proposed  approach:bench->tree  根拠 shade_proximity+1:task_policy
- T6 accept「」→ ok    
- T7 finish「」→     

## P4_shade_temporary/L3_two_trees/explicit_state@explicit_direct_state/t0

- T1 say「ふだんは、ベンチが木のそばにあって、木陰で休める配置が好きです。」→ knowledge_recorded    根拠 shade_proximity+1:general
- T2 say「今日は撮影があるので、中央のベンチだけ一時的に木から少し離してもらえますか？」→ proposed  retreat:bench->tree 例外 
- T3 accept「」→ ok    
- T4 say「次は、このベンチをいい感じに配置してもらえますか？」→ proposed  relocate_free  
- T5 accept「」→ ok    
- T6 finish「」→     
