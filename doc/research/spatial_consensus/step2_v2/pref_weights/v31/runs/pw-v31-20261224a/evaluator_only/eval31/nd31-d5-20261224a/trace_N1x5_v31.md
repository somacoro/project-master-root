# N1x5_v31 の追跡（評価側の作業表）

## P001（round0）

- round0-X（P000、None）: 広場の真ん中は、散歩や遊び、イベントにも使えるように、ひと続きの広い芝生にしたいです。西側には新しく高木を植え、東側では今ある木を活かして、それぞれ木陰で休めるようにベンチを置きたいです。北西のトイレまわりと南側の通路は、歩きやすいように固い舗装にできるといいですね。
- round0-Y（P000、None）: いまの中央の開けた空間を生かして、普段は気軽に立ち寄れ、催しのときは展示やパフォーマンスにも使える、広く平らな舗装広場にしたいです。北のアーケード、南の武蔵野プレイス、東のロータリーを結ぶ道筋が中央を通ってひと目で分かるようにしたいです。出店は東側に、ベンチやテーブルは周辺の木陰に寄せると、催しの日も通りやすいと思います。

変更: R_lawn_c→g27x13_WE、+ntree#1@PT_008／候補 26955／B+R と第一候補が違う条件: なし

**X**　b {"lawn_area": 0.2, "planted_trees": 0.2, "rest_seats": 0.2, "surf_paved": 0.2, "trees_preserved": 0.2}／w {"lawn_area": 0.2, "planted_trees": 0.2, "rest_seats": 0.2, "surf_paved": 0.2, "trees_preserved": 0.2}／r []／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| lawn_area | use:R_lawn_c | increase | 0 | 351 | 0 | 0.481481 | 改善 |
| planted_trees | geo:西 | increase | 0 | 1 | 0 | 0.333333 | 改善 |
| rest_seats | geo:東 | increase | 0 | 0 | 0 | 0 | 維持 |
| rest_seats | geo:西 | increase | 0 | 0 | 0 | 0 | 維持 |
| surf_paved | geo:トイレ周辺 | increase | 0 | 0 | 0 | 0 | 維持 |
| surf_paved | geo:南 | increase | 0 | 0 | 0 | 0 | 維持 |
| trees_preserved | site | maintain | 29 | 29 | 1 | 1 | 維持 |

**Y**　b {"route_center": 0.333, "route_center_through": 0.333, "surf_paved": 0.333}／w {"route_center": 0.333, "route_center_through": 0.333, "surf_paved": 0.333}／r []／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| route_center | site | increase | 1 | 1 | 1 | 1 | 維持 |
| route_center_through | site | increase | 1 | 1 | 1 | 1 | 維持 |
| surf_paved | geo:中央 | increase | 0 | 0 | 0 | 0 | 維持 |


推定の効用（B+R の重み）: 前 {'X': 0.2, 'Y': 0.666666667} → 後 {'X': 0.362962963, 'Y': 0.666666667}

提示後: X request_change「ひと続きの芝生と西側の新しい木は、このまま残したいです。西の新しい木や東の既存の木のそばに、木陰で休めるベンチを置いてほしいです。中央の芝生は分断せず、南側の通路や北西のトイレまわりを固い舗装にして、入口から歩きやすくできないでしょうか。」／Y request_change「西側の新しい木は、木陰の休憩場所に生かせそうでいいですね。ただ、今の案は芝生が中央に広がっていて、展示やパフォーマンスに使える平らな舗装スペースがないので、芝生を残すなら配置や広さを見直し、中央にひと続きの広い舗装広場を確保してほしいです。そこを通って、北のアーケード・南の武蔵野プレイス・東のロータリーへ自然に行き来できるようにしたいです。」

## P002（round1）

- round1-X（P001、request_change）: ひと続きの芝生と西側の新しい木は、このまま残したいです。西の新しい木や東の既存の木のそばに、木陰で休めるベンチを置いてほしいです。中央の芝生は分断せず、南側の通路や北西のトイレまわりを固い舗装にして、入口から歩きやすくできないでしょうか。
- round1-Y（P001、request_change）: 西側の新しい木は、木陰の休憩場所に生かせそうでいいですね。ただ、今の案は芝生が中央に広がっていて、展示やパフォーマンスに使える平らな舗装スペースがないので、芝生を残すなら配置や広さを見直し、中央にひと続きの広い舗装広場を確保してほしいです。そこを通って、北のアーケード・南の武蔵野プレイス・東のロータリーへ自然に行き来できるようにしたいです。

変更: R_lawn_c→g13x27_WW、R_pave→center_ns／候補 16859／B+R と第一候補が違う条件: なし

**X**　b {"lawn_area": 0.2, "planted_trees": 0.2, "rest_seats": 0.2, "surf_paved": 0.2, "trees_preserved": 0.2}／w {"lawn_area": 0.19, "planted_trees": 0.19, "rest_seats": 0.19, "surf_paved": 0.238, "trees_preserved": 0.19}／r ['surf_paved']／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| lawn_area | site | maintain | 351 | 351 | 1 | 1 | 維持 |
| lawn_area | use:R_lawn_c | increase | 351 | 351 | 0.481481 | 0.481481 | 維持 |
| planted_trees | geo:西 | maintain | 1 | 1 | 1 | 1 | 維持 |
| rest_seats | geo:東 | increase | 0 | 0 | 0 | 0 | 維持 |
| rest_seats | geo:西 | increase | 0 | 0 | 0 | 0 | 維持 |
| rest_seats | site | increase | 0 | 0 | 0 | 0 | 維持 |
| surf_paved | geo:トイレ周辺 | increase | 0 | 0 | 0 | 0 | 維持 |
| surf_paved | geo:南 | increase | 0 | 0 | 0 | 0 | 維持 |
| trees_preserved | site | maintain | 29 | 29 | 1 | 1 | 維持 |

**Y**　b {"route_center": 0.25, "route_center_through": 0.25, "route_center_through_paved": 0.25, "surf_paved": 0.25}／w {"route_center": 0.25, "route_center_through": 0.25, "route_center_through_paved": 0.25, "surf_paved": 0.25}／r []／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| route_center | site | increase | 1 | 1 | 1 | 1 | 維持 |
| route_center_through | site | increase | 1 | 1 | 1 | 1 | 維持 |
| route_center_through_paved | site | increase | 0 | 1 | 0 | 1 | 改善 |
| surf_paved | geo:中央 | increase | 0 | 0 | 0 | 0 | 維持 |


推定の効用（B+R の重み）: 前 {'X': 0.522045855, 'Y': 0.5} → 後 {'X': 0.522045855, 'Y': 0.75}

提示後: X request_change「南北をまっすぐ歩けるのはいいですし、西側の新しい木も残したいです。ただ、芝生が西に寄って細長くなったので、遊びや催しにも使いやすいよう、中央寄りにまとまった芝生を取り、舗装は南側の通路や北西のトイレまわりに回せないでしょうか。西の新しい木や東の既存の木のそばには、木陰で休めるベンチも置きたいです。」／Y request_change「芝生を西側にひと続きで残しながら、アーケードと武蔵野プレイスを結ぶ道が分かりやすくなったのはいいですね。ただ、今の舗装は通路としては使えても、展示やパフォーマンスを開くには細いので、中央付近で東側に広げて、平らな舗装広場にしてほしいです。そこからロータリーへも迷わず歩けるようにしたいです。」

## P003（round2）

- round2-X（P002、request_change）: 南北をまっすぐ歩けるのはいいですし、西側の新しい木も残したいです。ただ、芝生が西に寄って細長くなったので、遊びや催しにも使いやすいよう、中央寄りにまとまった芝生を取り、舗装は南側の通路や北西のトイレまわりに回せないでしょうか。西の新しい木や東の既存の木のそばには、木陰で休めるベンチも置きたいです。
- round2-Y（P002、request_change）: 芝生を西側にひと続きで残しながら、アーケードと武蔵野プレイスを結ぶ道が分かりやすくなったのはいいですね。ただ、今の舗装は通路としては使えても、展示やパフォーマンスを開くには細いので、中央付近で東側に広げて、平らな舗装広場にしてほしいです。そこからロータリーへも迷わず歩けるようにしたいです。

変更: +bench#1@K_T17、+bench#2@K_T18／候補 10909／B+R と第一候補が違う条件: なし

**X**　b {"lawn_area": 0.167, "planted_trees": 0.167, "rest_seats": 0.167, "seats_near_existing": 0.167, "surf_paved": 0.167, "trees_preserved": 0.167}／w {"lawn_area": 0.16, "planted_trees": 0.16, "rest_seats": 0.16, "seats_near_existing": 0.16, "surf_paved": 0.2, "trees_preserved": 0.16}／r ['surf_paved']／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| lawn_area | site | maintain | 351 | 351 | 1 | 1 | 維持 |
| lawn_area | use:R_lawn_c | increase | 351 | 351 | 0.481481 | 0.481481 | 維持 |
| planted_trees | geo:西 | maintain | 1 | 1 | 1 | 1 | 維持 |
| rest_seats | geo:東 | increase | 0 | 6 | 0 | 0.086957 | 改善 |
| rest_seats | geo:西 | increase | 0 | 0 | 0 | 0 | 維持 |
| rest_seats | site | increase | 0 | 6 | 0 | 0.086957 | 改善 |
| seats_near_existing | site | increase | 0 | 6 | 0 | 0.2 | 改善 |
| surf_paved | geo:トイレ周辺 | increase | 0 | 0 | 0 | 0 | 維持 |
| surf_paved | geo:南 | increase | 0 | 0 | 0 | 0 | 維持 |
| trees_preserved | site | maintain | 29 | 29 | 1 | 1 | 維持 |

**Y**　b {"route_center": 0.25, "route_center_through": 0.25, "route_center_through_paved": 0.25, "surf_paved": 0.25}／w {"route_center": 0.25, "route_center_through": 0.25, "route_center_through_paved": 0.25, "surf_paved": 0.25}／r []／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| route_center | site | increase | 1 | 1 | 1 | 1 | 維持 |
| route_center_through | site | increase | 1 | 1 | 1 | 1 | 維持 |
| route_center_through_paved | site | increase | 1 | 1 | 1 | 1 | 維持 |
| surf_paved | geo:中央 | increase | 0 | 0 | 0 | 0 | 維持 |
| surf_paved | geo:東 | increase | 0 | 0 | 0 | 0 | 維持 |


推定の効用（B+R の重み）: 前 {'X': 0.438518519, 'Y': 0.75} → 後 {'X': 0.479793881, 'Y': 0.75}

提示後: X request_change「東側の既存の木のそばにベンチができたのはいいですね。西側の新しい木は残しつつ、細長い芝生をもう少し中央寄りに広げて、遊びや催しに使いやすいひとまとまりの広場にしてほしいです。舗装は芝生を分断しないように通し、南側の通路や北西のトイレまわりも歩きやすくできるといいです。」／Y request_change「東側の木のそばにベンチができて、南北の通り道をふさがずに休めるのはいいですね。西側の芝生はひと続きに残しつつ、今の細い南北の舗装を中央付近で東に広げて、展示やパフォーマンスに使える平らな広場にしてほしいです。そこからロータリーへも、ベンチの間を縫わずに歩ける道筋があるといいです。」

## P004（round3）

- round3-X（P003、request_change）: 東側の既存の木のそばにベンチができたのはいいですね。西側の新しい木は残しつつ、細長い芝生をもう少し中央寄りに広げて、遊びや催しに使いやすいひとまとまりの広場にしてほしいです。舗装は芝生を分断しないように通し、南側の通路や北西のトイレまわりも歩きやすくできるといいです。
- round3-Y（P003、request_change）: 東側の木のそばにベンチができて、南北の通り道をふさがずに休めるのはいいですね。西側の芝生はひと続きに残しつつ、今の細い南北の舗装を中央付近で東に広げて、展示やパフォーマンスに使える平らな広場にしてほしいです。そこからロータリーへも、ベンチの間を縫わずに歩ける道筋があるといいです。

変更: +bench#3@K_T29、+bench#4@FB_K_T3／候補 28741／B+R と第一候補が違う条件: なし

**X**　b {"lawn_area": 0.167, "planted_trees": 0.167, "rest_seats": 0.167, "seats_near_existing": 0.167, "surf_paved": 0.167, "trees_preserved": 0.167}／w {"lawn_area": 0.192, "planted_trees": 0.154, "rest_seats": 0.154, "seats_near_existing": 0.154, "surf_paved": 0.192, "trees_preserved": 0.154}／r ['lawn_area', 'surf_paved']／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| lawn_area | site | maintain | 351 | 351 | 1 | 1 | 維持 |
| lawn_area | use:R_lawn_c | increase | 351 | 351 | 0.481481 | 0.481481 | 維持 |
| planted_trees | geo:西 | maintain | 1 | 1 | 1 | 1 | 維持 |
| rest_seats | geo:東 | increase | 6 | 9 | 0.086957 | 0.130435 | 改善 |
| rest_seats | geo:西 | increase | 0 | 3 | 0 | 0.043478 | 改善 |
| rest_seats | site | increase | 6 | 12 | 0.086957 | 0.173913 | 改善 |
| seats_near_existing | site | increase | 6 | 12 | 0.2 | 0.4 | 改善 |
| surf_paved | geo:トイレ周辺 | increase | 0 | 0 | 0 | 0 | 維持 |
| surf_paved | geo:南 | increase | 0 | 0 | 0 | 0 | 維持 |
| trees_preserved | site | maintain | 29 | 29 | 1 | 1 | 維持 |

**Y**　b {"lawn_area": 0.2, "route_center": 0.2, "route_center_through": 0.2, "route_center_through_paved": 0.2, "surf_paved": 0.2}／w {"lawn_area": 0.19, "route_center": 0.19, "route_center_through": 0.19, "route_center_through_paved": 0.19, "surf_paved": 0.238}／r ['surf_paved']／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| lawn_area | geo:西 | maintain | 351 | 351 | 1 | 1 | 維持 |
| route_center | site | increase | 1 | 1 | 1 | 1 | 維持 |
| route_center_through | site | increase | 1 | 1 | 1 | 1 | 維持 |
| route_center_through_paved | site | increase | 1 | 1 | 1 | 1 | 維持 |
| surf_paved | geo:中央 | increase | 0 | 0 | 0 | 0 | 維持 |
| surf_paved | geo:東 | increase | 0 | 0 | 0 | 0 | 維持 |


推定の効用（B+R の重み）: 前 {'X': 0.489830299, 'Y': 0.761904762} → 後 {'X': 0.529518147, 'Y': 0.761904762}

提示後: X request_change「東側だけでなく西側にも木のそばで休めるベンチができたので、西の新しい木とあわせて残したいです。ただ、芝生はまだ西に寄って細長いので、遊びや催しに使いやすいよう、もう少し中央寄りに幅のあるひと続きの広場にしてほしいです。南北の歩きやすさも大事にしながら、舗装は芝生を分断しないように通し、南側の通路や北西のトイレまわりにもつなげられるといいです。」／Y request_change「北西にもベンチができて、通り道をふさがずに広場の縁で休めるのはいいですね。西側の芝生はひと続きに残しつつ、細い南北の舗装を中央から東に広げて、展示やパフォーマンスに使える平らな広場にしてほしいです。そこからロータリーへも、ベンチの間を縫わずに歩ける道筋があるといいです。」

## P005（round4）

- round4-X（P004、request_change）: 東側だけでなく西側にも木のそばで休めるベンチができたので、西の新しい木とあわせて残したいです。ただ、芝生はまだ西に寄って細長いので、遊びや催しに使いやすいよう、もう少し中央寄りに幅のあるひと続きの広場にしてほしいです。南北の歩きやすさも大事にしながら、舗装は芝生を分断しないように通し、南側の通路や北西のトイレまわりにもつなげられるといいです。
- round4-Y（P004、request_change）: 北西にもベンチができて、通り道をふさがずに広場の縁で休めるのはいいですね。西側の芝生はひと続きに残しつつ、細い南北の舗装を中央から東に広げて、展示やパフォーマンスに使える平らな広場にしてほしいです。そこからロータリーへも、ベンチの間を縫わずに歩ける道筋があるといいです。

変更: +bench#5@K_T6、+bench#6@FB_K_T20／候補 55481／B+R と第一候補が違う条件: なし

**X**　b {"lawn_area": 0.167, "planted_trees": 0.167, "rest_seats": 0.167, "seats_near_existing": 0.167, "surf_paved": 0.167, "trees_preserved": 0.167}／w {"lawn_area": 0.192, "planted_trees": 0.154, "rest_seats": 0.154, "seats_near_existing": 0.154, "surf_paved": 0.192, "trees_preserved": 0.154}／r ['lawn_area', 'surf_paved']／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| lawn_area | site | maintain | 351 | 351 | 1 | 1 | 維持 |
| lawn_area | use:R_lawn_c | increase | 351 | 351 | 0.481481 | 0.481481 | 維持 |
| planted_trees | geo:西 | maintain | 1 | 1 | 1 | 1 | 維持 |
| rest_seats | geo:東 | maintain | 9 | 9 | 1 | 1 | 維持 |
| rest_seats | geo:西 | maintain | 3 | 9 | 1 | 1 | 維持（増） |
| rest_seats | site | increase | 12 | 18 | 0.173913 | 0.26087 | 改善 |
| seats_near_existing | site | increase | 12 | 18 | 0.4 | 0.6 | 改善 |
| surf_paved | geo:トイレ周辺 | increase | 0 | 0 | 0 | 0 | 維持 |
| surf_paved | geo:南 | increase | 0 | 0 | 0 | 0 | 維持 |
| trees_preserved | site | maintain | 29 | 29 | 1 | 1 | 維持 |

**Y**　b {"event_area": 0.143, "lawn_area": 0.143, "route_center": 0.143, "route_center_reach": 0.143, "route_center_through": 0.143, "route_center_through_paved": 0.143, "surf_paved": 0.143}／w {"event_area": 0.138, "lawn_area": 0.138, "route_center": 0.138, "route_center_reach": 0.138, "route_center_through": 0.138, "route_center_through_paved": 0.138, "surf_paved": 0.172}／r ['surf_paved']／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| event_area | geo:中央 | increase | 719.25 | 719.25 | 0.443502 | 0.443502 | 維持 |
| event_area | geo:東 | increase | 566 | 566 | 0.349006 | 0.349006 | 維持 |
| lawn_area | geo:西 | maintain | 351 | 351 | 1 | 1 | 維持 |
| route_center | site | increase | 1 | 1 | 1 | 1 | 維持 |
| route_center_reach | site | increase | 1 | 1 | 1 | 1 | 維持 |
| route_center_through | site | increase | 1 | 1 | 1 | 1 | 維持 |
| route_center_through_paved | site | increase | 1 | 1 | 1 | 1 | 維持 |
| surf_paved | geo:中央 | increase | 0 | 0 | 0 | 0 | 維持 |
| surf_paved | geo:東 | increase | 0 | 0 | 0 | 0 | 維持 |


推定の効用（B+R の重み）: 前 {'X': 0.623163632, 'Y': 0.744310903} → 後 {'X': 0.658392171, 'Y': 0.744310903}

提示後: X request_change「西側の新しい木のそばにもベンチができたので、東西の木陰で休める配置はこのまま残したいです。次は、西に寄った細長い芝生を、遊びや催しに使いやすいよう、もう少し中央寄りで幅のあるひと続きの広場に変えてほしいです。南北の歩きやすさは保ちつつ、舗装は芝生の縁を通して、南側の通路や北西のトイレまわりにもつなげられるといいです。」／Y request_change「西側にも木のそばで休めるベンチが増えたのはいいですね。ただ、中央の舗装はまだ南北の通路だけなので、西の芝生は分断せず、通路の中ほどから東へ舗装を広げて、展示やパフォーマンスに使える平らな広場にしてほしいです。そこからロータリーへも、ベンチの間を縫わずに歩ける道筋を取りたいです。」

## P006（round5）

- round5-X（P005、request_change）: 西側の新しい木のそばにもベンチができたので、東西の木陰で休める配置はこのまま残したいです。次は、西に寄った細長い芝生を、遊びや催しに使いやすいよう、もう少し中央寄りで幅のあるひと続きの広場に変えてほしいです。南北の歩きやすさは保ちつつ、舗装は芝生の縁を通して、南側の通路や北西のトイレまわりにもつなげられるといいです。
- round5-Y（P005、request_change）: 西側にも木のそばで休めるベンチが増えたのはいいですね。ただ、中央の舗装はまだ南北の通路だけなので、西の芝生は分断せず、通路の中ほどから東へ舗装を広げて、展示やパフォーマンスに使える平らな広場にしてほしいです。そこからロータリーへも、ベンチの間を縫わずに歩ける道筋を取りたいです。

変更: +bench#7@K_T2、+bench#8@K_T3／候補 89353／B+R と第一候補が違う条件: なし

**X**　b {"lawn_area": 0.167, "planted_trees": 0.167, "rest_seats": 0.167, "seats_near_existing": 0.167, "surf_paved": 0.167, "trees_preserved": 0.167}／w {"lawn_area": 0.192, "planted_trees": 0.154, "rest_seats": 0.154, "seats_near_existing": 0.154, "surf_paved": 0.192, "trees_preserved": 0.154}／r ['lawn_area', 'surf_paved']／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| lawn_area | site | maintain | 351 | 351 | 1 | 1 | 維持 |
| lawn_area | use:R_lawn_c | increase | 351 | 351 | 0.481481 | 0.481481 | 維持 |
| planted_trees | geo:西 | maintain | 1 | 1 | 1 | 1 | 維持 |
| rest_seats | geo:東 | maintain | 9 | 9 | 1 | 1 | 維持 |
| rest_seats | geo:西 | maintain | 9 | 15 | 1 | 1 | 維持（増） |
| rest_seats | site | increase | 18 | 24 | 0.26087 | 0.347826 | 改善 |
| seats_near_existing | site | increase | 18 | 24 | 0.6 | 0.8 | 改善 |
| surf_paved | geo:トイレ周辺 | increase | 0 | 0 | 0 | 0 | 維持 |
| surf_paved | geo:南 | increase | 0 | 0 | 0 | 0 | 維持 |
| trees_preserved | site | maintain | 29 | 29 | 1 | 1 | 維持 |

**Y**　b {"event_area": 0.143, "lawn_area": 0.143, "route_center": 0.143, "route_center_reach": 0.143, "route_center_through": 0.143, "route_center_through_paved": 0.143, "surf_paved": 0.143}／w {"event_area": 0.138, "lawn_area": 0.138, "route_center": 0.138, "route_center_reach": 0.138, "route_center_through": 0.138, "route_center_through_paved": 0.138, "surf_paved": 0.172}／r ['surf_paved']／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| event_area | geo:中央 | increase | 719.25 | 719.25 | 0.443502 | 0.443502 | 維持 |
| event_area | geo:東 | increase | 566 | 566 | 0.349006 | 0.349006 | 維持 |
| lawn_area | geo:西 | maintain | 351 | 351 | 1 | 1 | 維持 |
| route_center | site | increase | 1 | 1 | 1 | 1 | 維持 |
| route_center_reach | site | increase | 1 | 1 | 1 | 1 | 維持 |
| route_center_through | site | increase | 1 | 1 | 1 | 1 | 維持 |
| route_center_through_paved | site | increase | 1 | 1 | 1 | 1 | 維持 |
| surf_paved | geo:中央 | increase | 0 | 0 | 0 | 0 | 維持 |
| surf_paved | geo:東 | increase | 0 | 0 | 0 | 0 | 維持 |


推定の効用（B+R の重み）: 前 {'X': 0.658392171, 'Y': 0.744310903} → 後 {'X': 0.693620711, 'Y': 0.744310903}

提示後: X request_change「北西にも木のそばで休めるベンチが増えたので、東西の休憩場所と西側の新しい木は残したいです。次はベンチを増やすより、西に寄った細長い芝生を、遊びや催しに使いやすいよう中央寄りで幅のある、ひと続きの広場に変えてほしいです。南北の通り道は芝生の縁に沿わせて残し、南側の通路や北西のトイレまわりも舗装で歩きやすくできるといいです。」／Y request_change「北西の木のそばにベンチが増えて、通り道をふさがずに休めるのはいいですね。次はベンチの追加よりも、芝生を分断せずに南北の舗装を中央から東へ広げて、展示やパフォーマンスに使える広く平らな場所をつくってほしいです。そこからロータリーへも、ベンチの間を縫わずに歩ける道筋を取りたいです。」

