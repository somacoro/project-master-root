# 最終PPTXの読み取り検証

実施時刻：2026-12-04T07:24:20.730376+00:00

結果：合格（39/39検証）

PPTXの実際のノートbodyだけを抽出し、原稿・共通データとの一致を確認しています。文字列の比較では改行コード以外を変更していません。

|検証|結果|
|---|---|
|required_files|合格|
|slide_data_count|合格|
|main39_appendix34|合格|
|data_page_sequence|合格|
|part_sequence|合格|
|main_id_sequence|合格|
|appendix_old83_116_one_to_one|合格|
|old116_coverage|合格|
|appendix_content_structure_preserved|合格|
|notes_full_73_nonempty|合格|
|manuscript_note_blocks_73|合格|
|manuscript_page_ids|合格|
|notes_json_equals_manuscript_exact|合格|
|notes_spoken_reference_separation|合格|
|notes_page_ids_and_mapping|合格|
|pptx_zip_crc|合格|
|pptx_xml_well_formed|合格|
|pptx_slide_count73|合格|
|slide_aspect16_9|合格|
|notes_one_body_placeholder_per_slide|合格|
|notes_pptx_equals_json_exact|合格|
|notes_pptx_equals_manuscript_exact|合格|
|editable_native_text_all73|合格|
|editable_native_tables_present|合格|
|no_slide_bitmap_replacement|合格|
|native_text_table_font|合格|
|page_index_73_exact|合格|
|old_to_new_index116_exact|合格|
|source_map73_ids|合格|
|related_research10_papers13_slides|合格|
|correction1_benchpres152_and5|合格|
|correction2_episode_limited_to_local_uncertain|合格|
|correction3_unreached_success0_denominator|合格|
|correction4_guarantee_observation_scope|合格|
|correction5_long_restrictions0of8_unverified|合格|
|superseded_misleading_phrases_absent|合格|
|rendered_pngs73_present16_9|合格|
|layout_builder_precheck|合格|
|protected_originals_unchanged|合格|

## 確認範囲と未確認事項

- PowerPointアプリ上の実表示・修復警告・ノート表示は、このスクリプトでは未確認です。
- 保存済みPNGの存在・寸法は確認しますが、文字切れ・重なり・数式の読みやすさは別途目視確認が必要です。
- 出典や研究結果の独立再実験は行っていません。

主要項目：本編39枚・付録34枚、旧83〜116の1対1保持、ページ索引、旧116枚からの対応、指定5訂正、編集可能なネイティブ文字・表、ヒラギノ角ゴシックW3の明示指定、ノート73件の3者一致。
