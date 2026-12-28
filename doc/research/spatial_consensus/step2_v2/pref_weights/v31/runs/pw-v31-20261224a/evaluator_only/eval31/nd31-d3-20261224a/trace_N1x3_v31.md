# N1x3_v31 の追跡（評価側の作業表）

## P001（round0）

- round0-X（P000、None）: 広場の真ん中には、散歩や遊び、イベントに使えるように、ひと続きの広い芝生を取りたいです。西側には新しく高木を植え、東側などでは今ある木を活かして、それぞれ木陰で休めるようにベンチを置きたいです。トイレの周りと南側の通路は、歩きやすいように固い舗装にしたいです。
- round0-Y（P000、None）: まず、西の並木側と東のロータリー側の両方に、今ある木のそばでひと休みできるベンチを置きたいです。南の武蔵野プレイス側には、ベンチとテーブルを組み合わせて、みんなで集まって過ごせる場所をつくりたいです。中央は芝生にこだわらず広く空けて、北側のステージと一緒にイベントに使えるようにしたいです。

変更: R_lawn_c→large、+stage#1@ST_N05_in／候補 26955／B+R と第一候補が違う条件: なし

**X**　b {"lawn_area": 0.25, "planted_trees": 0.25, "seats_near_existing": 0.25, "surf_paved": 0.25}／w {"lawn_area": 0.25, "planted_trees": 0.25, "seats_near_existing": 0.25, "surf_paved": 0.25}／r []／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| lawn_area | use:R_lawn_c | increase | 0 | 727.5 | 0 | 0.997942 | 改善 |
| planted_trees | geo:西 | increase | 0 | 0 | 0 | 0 | 維持 |
| seats_near_existing | geo:東 | increase | 0 | 0 | 0 | 0 | 維持 |
| surf_paved | geo:トイレ周辺 | increase | 0 | 0 | 0 | 0 | 維持 |
| surf_paved | geo:南 | increase | 0 | 0 | 0 | 0 | 維持 |

**Y**　b {"event_area": 0.25, "seats_near_existing": 0.25, "social_spots": 0.25, "stage_center_link": 0.25}／w {"event_area": 0.25, "seats_near_existing": 0.25, "social_spots": 0.25, "stage_center_link": 0.25}／r []／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| event_area | geo:中央 | increase | 726.25 | 726.25 | 0.447819 | 0.447819 | 維持 |
| seats_near_existing | geo:東 | increase | 0 | 0 | 0 | 0 | 維持 |
| seats_near_existing | geo:西 | increase | 0 | 0 | 0 | 0 | 維持 |
| social_spots | geo:南 | increase | 0 | 0 | 0 | 0 | 維持 |
| stage_center_link | site | increase | 0 | 1 | 0 | 1 | 改善 |


推定の効用（B+R の重み）: 前 {'X': 0.0, 'Y': 0.111954679} → 後 {'X': 0.249485597, 'Y': 0.361954679}

提示後: X request_change「中央にひと続きの広い芝生が取れていて、北側のステージと合わせてイベントにも使えるので、この配置は残したいです。次は芝生を狭めずに、西の並木側に高木を植えて、そのそばに木陰で休めるベンチを置きたいです。東側も既存の木を活かしてベンチを置き、トイレ周りと南側の通路は固い舗装で歩きやすくしたいです。」／Y request_change「北側のステージと広い中央の芝生を一緒にイベントに使える配置はいいと思います。まだ座れる場所がないので、まず西の並木側と東のロータリー側の両方に、今ある木のそばにベンチを置いてほしいです。そのうえで、南の武蔵野プレイス側にもベンチとテーブルを置いて、集まって過ごせる場所をつくりたいです。」

## P002（round1）

- round1-X（P001、request_change）: 中央にひと続きの広い芝生が取れていて、北側のステージと合わせてイベントにも使えるので、この配置は残したいです。次は芝生を狭めずに、西の並木側に高木を植えて、そのそばに木陰で休めるベンチを置きたいです。東側も既存の木を活かしてベンチを置き、トイレ周りと南側の通路は固い舗装で歩きやすくしたいです。
- round1-Y（P001、request_change）: 北側のステージと広い中央の芝生を一緒にイベントに使える配置はいいと思います。まだ座れる場所がないので、まず西の並木側と東のロータリー側の両方に、今ある木のそばにベンチを置いてほしいです。そのうえで、南の武蔵野プレイス側にもベンチとテーブルを置いて、集まって過ごせる場所をつくりたいです。

変更: +ntree#1@PT_001、+ntree#2@PT_003／候補 14451／B+R と第一候補が違う条件: なし

**X**　b {"lawn_area": 0.143, "planted_trees": 0.143, "seats_near_existing": 0.143, "seats_near_planted": 0.143, "stage_center_link": 0.143, "surf_paved": 0.143, "trees_preserved": 0.143}／w {"lawn_area": 0.129, "planted_trees": 0.161, "seats_near_existing": 0.161, "seats_near_planted": 0.129, "stage_center_link": 0.129, "surf_paved": 0.161, "trees_preserved": 0.129}／r ['planted_trees', 'seats_near_existing', 'surf_paved']／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| lawn_area | site | maintain | 727.5 | 727.5 | 1 | 1 | 維持 |
| lawn_area | use:R_lawn_c | maintain | 727.5 | 727.5 | 1 | 1 | 維持 |
| planted_trees | geo:西 | increase | 0 | 2 | 0 | 0.666667 | 改善 |
| seats_near_existing | geo:東 | increase | 0 | 0 | 0 | 0 | 維持 |
| stage_center_link | site | maintain | 1 | 1 | 1 | 1 | 維持 |
| surf_paved | geo:トイレ周辺 | increase | 0 | 0 | 0 | 0 | 維持 |
| surf_paved | geo:南 | increase | 0 | 0 | 0 | 0 | 維持 |
| trees_preserved | site | maintain | 29 | 29 | 1 | 1 | 維持 |
| seats_near_planted | site | op_increase | 0 | 0 | 0 | 0 | 維持 |

**Y**　b {"event_area": 0.25, "seats_near_existing": 0.25, "social_spots": 0.25, "stage_center_link": 0.25}／w {"event_area": 0.235, "seats_near_existing": 0.294, "social_spots": 0.235, "stage_center_link": 0.235}／r ['seats_near_existing']／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| event_area | geo:中央 | increase | 726.25 | 726.25 | 0.447819 | 0.447819 | 維持 |
| seats_near_existing | geo:東 | increase | 0 | 0 | 0 | 0 | 維持 |
| seats_near_existing | geo:西 | increase | 0 | 0 | 0 | 0 | 維持 |
| social_spots | geo:南 | increase | 0 | 0 | 0 | 0 | 維持 |
| stage_center_link | site | increase | 1 | 1 | 1 | 1 | 維持 |


推定の効用（B+R の重み）: 前 {'X': 0.387096774, 'Y': 0.340663227} → 後 {'X': 0.494623656, 'Y': 0.340663227}

提示後: X request_change「中央のひと続きの広い芝生は、このまま残したいです。新しい木は南寄りに入っていますが、西の並木側にも高木を植え、東側は既存の木を活かして、両側に木陰で休めるベンチを置きたいです。トイレ周りと南側の通路も、芝生を狭めずに固い舗装で歩きやすくしたいです。」／Y request_change「北のステージと広い中央の芝生は、このまま一緒にイベントに使える配置でいいと思います。南に木が増えましたが、まだ座れる場所がないので、次は西の並木側と東のロータリー側の両方に、木のそばにベンチを置いてほしいです。そのあと、南の武蔵野プレイス側にもベンチとテーブルを組み合わせて、集まって過ごせる場所をつくりたいです。」

## P003（round2）

- round2-X（P002、request_change）: 中央のひと続きの広い芝生は、このまま残したいです。新しい木は南寄りに入っていますが、西の並木側にも高木を植え、東側は既存の木を活かして、両側に木陰で休めるベンチを置きたいです。トイレ周りと南側の通路も、芝生を狭めずに固い舗装で歩きやすくしたいです。
- round2-Y（P002、request_change）: 北のステージと広い中央の芝生は、このまま一緒にイベントに使える配置でいいと思います。南に木が増えましたが、まだ座れる場所がないので、次は西の並木側と東のロータリー側の両方に、木のそばにベンチを置いてほしいです。そのあと、南の武蔵野プレイス側にもベンチとテーブルを組み合わせて、集まって過ごせる場所をつくりたいです。

変更: +bench#1@K_T15、+bench#2@K_T29／候補 13390／B+R と第一候補が違う条件: なし

**X**　b {"lawn_area": 0.143, "planted_trees": 0.143, "rest_seats": 0.143, "seats_near_existing": 0.143, "stage_center_link": 0.143, "surf_paved": 0.143, "trees_preserved": 0.143}／w {"lawn_area": 0.138, "planted_trees": 0.138, "rest_seats": 0.138, "seats_near_existing": 0.138, "stage_center_link": 0.138, "surf_paved": 0.172, "trees_preserved": 0.138}／r ['surf_paved']／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| lawn_area | site | maintain | 727.5 | 727.5 | 1 | 1 | 維持 |
| lawn_area | use:R_lawn_c | maintain | 727.5 | 727.5 | 1 | 1 | 維持 |
| planted_trees | geo:西 | increase | 2 | 2 | 0.666667 | 0.666667 | 維持 |
| rest_seats | geo:東 | increase | 0 | 6 | 0 | 0.086957 | 改善 |
| rest_seats | geo:西 | increase | 0 | 0 | 0 | 0 | 維持 |
| seats_near_existing | geo:東 | increase | 0 | 6 | 0 | 0.2 | 改善 |
| stage_center_link | site | maintain | 1 | 1 | 1 | 1 | 維持 |
| surf_paved | geo:トイレ周辺 | increase | 0 | 0 | 0 | 0 | 維持 |
| surf_paved | geo:南 | increase | 0 | 0 | 0 | 0 | 維持 |
| trees_preserved | site | maintain | 29 | 29 | 1 | 1 | 維持 |

**Y**　b {"event_area": 0.2, "seats_near_any_tree": 0.2, "seats_near_existing": 0.2, "social_spots": 0.2, "stage_center_link": 0.2}／w {"event_area": 0.2, "seats_near_any_tree": 0.2, "seats_near_existing": 0.2, "social_spots": 0.2, "stage_center_link": 0.2}／r []／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| event_area | geo:中央 | increase | 726.25 | 726.25 | 0.447819 | 0.447819 | 維持 |
| seats_near_existing | geo:東 | increase | 0 | 6 | 0 | 0.2 | 改善 |
| seats_near_existing | geo:西 | increase | 0 | 0 | 0 | 0 | 維持 |
| social_spots | geo:南 | increase | 0 | 0 | 0 | 0 | 維持 |
| stage_center_link | site | increase | 1 | 1 | 1 | 1 | 維持 |
| seats_near_any_tree | geo:西 | op_increase | 0 | 0 | 0 | 0 | 維持 |
| seats_near_any_tree | geo:東 | op_increase | 0 | 6 | 0 | 0.2 | 改善 |


推定の効用（B+R の重み）: 前 {'X': 0.505747126, 'Y': 0.289563743} → 後 {'X': 0.539330335, 'Y': 0.329563743}

提示後: X request_change「中央の広い芝生はこのまま残したいですし、北東と南東に木のそばで休めるベンチができたのもいいですね。新しい木はまだ南寄りなので、西の並木側にも高木を植えて、そのそばにベンチを置きたいです。トイレの周りと南側の通路も、芝生を狭めずに固い舗装で歩きやすくしてほしいです。」／Y request_change「北のステージと広い中央の芝生はそのままに、北東の木のそばにできたベンチも残したいです。西の並木側にはまだ座る場所がないので、次はそちらの木のそばにもベンチを置いてほしいです。南側は、今あるベンチにテーブルを組み合わせて、みんなで集まって過ごせる場所にしたいです。」

## P004（round3）

- round3-X（P003、request_change）: 中央の広い芝生はこのまま残したいですし、北東と南東に木のそばで休めるベンチができたのもいいですね。新しい木はまだ南寄りなので、西の並木側にも高木を植えて、そのそばにベンチを置きたいです。トイレの周りと南側の通路も、芝生を狭めずに固い舗装で歩きやすくしてほしいです。
- round3-Y（P003、request_change）: 北のステージと広い中央の芝生はそのままに、北東の木のそばにできたベンチも残したいです。西の並木側にはまだ座る場所がないので、次はそちらの木のそばにもベンチを置いてほしいです。南側は、今あるベンチにテーブルを組み合わせて、みんなで集まって過ごせる場所にしたいです。

変更: +bench#3@K_T6、+ntree#3@PT_008／候補 33771／B+R と第一候補が違う条件: なし

**X**　b {"lawn_area": 0.125, "planted_trees": 0.125, "rest_seats": 0.125, "seats_near_existing": 0.125, "seats_near_planted": 0.125, "stage_center_link": 0.125, "surf_paved": 0.125, "trees_preserved": 0.125}／w {"lawn_area": 0.118, "planted_trees": 0.147, "rest_seats": 0.118, "seats_near_existing": 0.118, "seats_near_planted": 0.118, "stage_center_link": 0.118, "surf_paved": 0.147, "trees_preserved": 0.118}／r ['planted_trees', 'surf_paved']／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| lawn_area | site | maintain | 727.5 | 727.5 | 1 | 1 | 維持 |
| lawn_area | use:R_lawn_c | maintain | 727.5 | 727.5 | 1 | 1 | 維持 |
| planted_trees | geo:西 | increase | 2 | 3 | 0.666667 | 1 | 改善 |
| rest_seats | geo:東 | increase | 6 | 6 | 0.086957 | 0.086957 | 維持 |
| rest_seats | geo:西 | increase | 0 | 3 | 0 | 0.043478 | 改善 |
| seats_near_existing | geo:東 | increase | 6 | 6 | 0.2 | 0.2 | 維持 |
| seats_near_planted | site | increase | 0 | 3 | 0 | 0.1 | 改善 |
| stage_center_link | site | maintain | 1 | 1 | 1 | 1 | 維持 |
| surf_paved | geo:トイレ周辺 | increase | 0 | 0 | 0 | 0 | 維持 |
| surf_paved | geo:南 | increase | 0 | 0 | 0 | 0 | 維持 |
| trees_preserved | site | maintain | 29 | 29 | 1 | 1 | 維持 |

**Y**　b {"event_area": 0.143, "lawn_area": 0.143, "seats_near_any_tree": 0.143, "seats_near_existing": 0.143, "social_spots": 0.143, "stage_center_link": 0.143, "stage_count": 0.143}／w {"event_area": 0.143, "lawn_area": 0.143, "seats_near_any_tree": 0.143, "seats_near_existing": 0.143, "social_spots": 0.143, "stage_center_link": 0.143, "stage_count": 0.143}／r []／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| event_area | geo:中央 | increase | 726.25 | 726.25 | 0.447819 | 0.447819 | 維持 |
| lawn_area | use:R_lawn_c | maintain | 727.5 | 727.5 | 1 | 1 | 維持 |
| seats_near_any_tree | site | maintain | 6 | 9 | 1 | 1 | 維持（増） |
| seats_near_any_tree | geo:西 | op_increase | 0 | 3 | 0 | 0.1 | 改善 |
| seats_near_existing | geo:東 | increase | 6 | 6 | 0.2 | 0.2 | 維持 |
| seats_near_existing | geo:西 | increase | 0 | 3 | 0 | 0.1 | 改善 |
| social_spots | geo:南 | increase | 0 | 0 | 0 | 0 | 維持 |
| stage_center_link | site | increase | 1 | 1 | 1 | 1 | 維持 |
| stage_count | geo:北 | maintain | 1 | 1 | 1 | 1 | 維持 |


推定の効用（B+R の重み）: 前 {'X': 0.479624893, 'Y': 0.578259817} → 後 {'X': 0.542966752, 'Y': 0.592545531}

提示後: X request_change「中央の広い芝生がそのままで、西の並木側にも新しい木とベンチが入ったので、この配置は残したいです。あとは、芝生を狭めずに、北西のトイレ周りと南側の通路に固い舗装を入れて、歩きやすくしてほしいです。」／Y request_change「西の並木側にも木のそばにベンチができたので、東側とあわせて両側でひと休みできるのがいいですね。北のステージと広い中央の芝生はそのままに、次は南の武蔵野プレイス側で、南東のベンチにテーブルを組み合わせて、みんなで集まって過ごせる場所にしたいです。」

## P005（round4）

- round4-X（P004、request_change）: 中央の広い芝生がそのままで、西の並木側にも新しい木とベンチが入ったので、この配置は残したいです。あとは、芝生を狭めずに、北西のトイレ周りと南側の通路に固い舗装を入れて、歩きやすくしてほしいです。
- round4-Y（P004、request_change）: 西の並木側にも木のそばにベンチができたので、東側とあわせて両側でひと休みできるのがいいですね。北のステージと広い中央の芝生はそのままに、次は南の武蔵野プレイス側で、南東のベンチにテーブルを組み合わせて、みんなで集まって過ごせる場所にしたいです。

変更: +bench#4@K_T16、+bench#5@K_T26／候補 37828／B+R と第一候補が違う条件: なし

**X**　b {"lawn_area": 0.111, "planted_trees": 0.111, "rest_seats": 0.111, "seats": 0.111, "seats_near_existing": 0.111, "seats_near_planted": 0.111, "stage_center_link": 0.111, "surf_paved": 0.111, "trees_preserved": 0.111}／w {"lawn_area": 0.108, "planted_trees": 0.108, "rest_seats": 0.108, "seats": 0.108, "seats_near_existing": 0.108, "seats_near_planted": 0.108, "stage_center_link": 0.108, "surf_paved": 0.135, "trees_preserved": 0.108}／r ['surf_paved']／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| lawn_area | site | maintain | 727.5 | 727.5 | 1 | 1 | 維持 |
| lawn_area | use:R_lawn_c | maintain | 727.5 | 727.5 | 1 | 1 | 維持 |
| planted_trees | geo:西 | maintain | 3 | 3 | 1 | 1 | 維持 |
| rest_seats | geo:東 | increase | 6 | 12 | 0.086957 | 0.173913 | 改善 |
| rest_seats | geo:西 | increase | 3 | 3 | 0.043478 | 0.043478 | 維持 |
| seats | geo:西 | maintain | 3 | 3 | 1 | 1 | 維持 |
| seats_near_existing | geo:東 | increase | 6 | 12 | 0.2 | 0.4 | 改善 |
| seats_near_planted | site | increase | 3 | 3 | 0.1 | 0.1 | 維持 |
| stage_center_link | site | maintain | 1 | 1 | 1 | 1 | 維持 |
| surf_paved | geo:トイレ周辺 | increase | 0 | 0 | 0 | 0 | 維持 |
| surf_paved | geo:南 | increase | 0 | 0 | 0 | 0 | 維持 |
| trees_preserved | site | maintain | 29 | 29 | 1 | 1 | 維持 |

**Y**　b {"event_area": 0.143, "lawn_area": 0.143, "seats_near_any_tree": 0.143, "seats_near_existing": 0.143, "social_spots": 0.143, "stage_center_link": 0.143, "stage_count": 0.143}／w {"event_area": 0.143, "lawn_area": 0.143, "seats_near_any_tree": 0.143, "seats_near_existing": 0.143, "social_spots": 0.143, "stage_center_link": 0.143, "stage_count": 0.143}／r []／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| event_area | geo:中央 | increase | 726.25 | 726.25 | 0.447819 | 0.447819 | 維持 |
| lawn_area | use:R_lawn_c | maintain | 727.5 | 727.5 | 1 | 1 | 維持 |
| seats_near_any_tree | site | maintain | 9 | 15 | 1 | 1 | 維持（増） |
| seats_near_existing | geo:東 | increase | 6 | 12 | 0.2 | 0.4 | 改善 |
| seats_near_existing | geo:西 | increase | 3 | 3 | 0.1 | 0.1 | 維持 |
| social_spots | geo:南 | increase | 0 | 0 | 0 | 0 | 維持 |
| stage_center_link | site | increase | 1 | 1 | 1 | 1 | 維持 |
| stage_count | geo:北 | maintain | 1 | 1 | 1 | 1 | 維持 |


推定の効用（B+R の重み）: 前 {'X': 0.580023502, 'Y': 0.656831245} → 後 {'X': 0.606345476, 'Y': 0.671116959}

提示後: X request_change「中央の広い芝生と西側の新しい木はこのまま残したいですし、東側と南側にも木のそばで休めるベンチが増えたのはいいですね。まだ舗装が入っていないので、芝生を狭めずに、北西のトイレ周りと南の武蔵野プレイス側の通路を固い舗装にして、歩きやすくしてほしいです。」／Y request_change「東西とも木のそばでひと休みできるようになったので、今のベンチの配置は残したいです。北のステージと中央の広い芝生はそのままに、南の武蔵野プレイス側に増えたベンチのそばにテーブルを置いて、みんなで集まって過ごせる場所にしてほしいです。」

## P006（round5）

- round5-X（P005、request_change）: 中央の広い芝生と西側の新しい木はこのまま残したいですし、東側と南側にも木のそばで休めるベンチが増えたのはいいですね。まだ舗装が入っていないので、芝生を狭めずに、北西のトイレ周りと南の武蔵野プレイス側の通路を固い舗装にして、歩きやすくしてほしいです。
- round5-Y（P005、request_change）: 東西とも木のそばでひと休みできるようになったので、今のベンチの配置は残したいです。北のステージと中央の広い芝生はそのままに、南の武蔵野プレイス側に増えたベンチのそばにテーブルを置いて、みんなで集まって過ごせる場所にしてほしいです。

変更: +bench#6@K_T17、+table#1@TB_K_T5／候補 65238／B+R と第一候補が違う条件: なし

**X**　b {"lawn_area": 0.111, "planted_trees": 0.111, "rest_seats": 0.111, "seats": 0.111, "seats_near_existing": 0.111, "seats_near_planted": 0.111, "stage_center_link": 0.111, "surf_paved": 0.111, "trees_preserved": 0.111}／w {"lawn_area": 0.108, "planted_trees": 0.108, "rest_seats": 0.108, "seats": 0.108, "seats_near_existing": 0.108, "seats_near_planted": 0.108, "stage_center_link": 0.108, "surf_paved": 0.135, "trees_preserved": 0.108}／r ['surf_paved']／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| lawn_area | site | maintain | 727.5 | 727.5 | 1 | 1 | 維持 |
| lawn_area | use:R_lawn_c | maintain | 727.5 | 727.5 | 1 | 1 | 維持 |
| planted_trees | geo:西 | maintain | 3 | 3 | 1 | 1 | 維持 |
| rest_seats | geo:東 | increase | 12 | 15 | 0.173913 | 0.217391 | 改善 |
| rest_seats | geo:西 | increase | 3 | 3 | 0.043478 | 0.043478 | 維持 |
| seats | geo:西 | maintain | 3 | 3 | 1 | 1 | 維持 |
| seats_near_existing | geo:東 | increase | 12 | 15 | 0.4 | 0.5 | 改善 |
| seats_near_planted | site | increase | 3 | 3 | 0.1 | 0.1 | 維持 |
| stage_center_link | site | maintain | 1 | 1 | 1 | 1 | 維持 |
| surf_paved | geo:トイレ周辺 | increase | 0 | 0 | 0 | 0 | 維持 |
| surf_paved | geo:南 | increase | 0 | 0 | 0 | 0 | 維持 |
| trees_preserved | site | maintain | 29 | 29 | 1 | 1 | 維持 |

**Y**　b {"event_area": 0.111, "lawn_area": 0.111, "rest_seats": 0.111, "seats_near_any_tree": 0.111, "seats_near_existing": 0.111, "social_spots": 0.111, "stage_center_link": 0.111, "stage_count": 0.111, "table_count": 0.111}／w {"event_area": 0.111, "lawn_area": 0.111, "rest_seats": 0.111, "seats_near_any_tree": 0.111, "seats_near_existing": 0.111, "social_spots": 0.111, "stage_center_link": 0.111, "stage_count": 0.111, "table_count": 0.111}／r []／除外 []

| 項目 | 範囲 | 種類 | 前 | 後 | s 前 | s 後 | 影響 |
|---|---|---|---:|---:|---:|---:|---|
| event_area | geo:中央 | increase | 726.25 | 726.25 | 0.447819 | 0.447819 | 維持 |
| lawn_area | use:R_lawn_c | maintain | 727.5 | 727.5 | 1 | 1 | 維持 |
| rest_seats | geo:東 | maintain | 12 | 15 | 1 | 1 | 維持（増） |
| rest_seats | geo:西 | maintain | 3 | 3 | 1 | 1 | 維持 |
| seats_near_any_tree | site | maintain | 15 | 18 | 1 | 1 | 維持（増） |
| seats_near_existing | geo:東 | increase | 12 | 15 | 0.4 | 0.5 | 改善 |
| seats_near_existing | geo:西 | increase | 3 | 3 | 0.1 | 0.1 | 維持 |
| social_spots | geo:南 | increase | 0 | 0 | 0 | 0 | 維持 |
| stage_center_link | site | increase | 1 | 1 | 1 | 1 | 維持 |
| stage_count | geo:北 | maintain | 1 | 1 | 1 | 1 | 維持 |
| table_count | site | op_target | 0 | 1 | 0 | 1 | 改善 |


推定の効用（B+R の重み）: 前 {'X': 0.606345476, 'Y': 0.633090968} → 後 {'X': 0.619506463, 'Y': 0.749757635}

提示後: X request_change「中央のひと続きの広い芝生と、西側の新しい木や東西の木のそばで休めるベンチは、このまま残したいです。まだ舗装が入っていないので、芝生を狭めずに、北西のトイレ周りと南の武蔵野プレイス側の通路を固い舗装にして歩きやすくしてほしいです。」／Y request_change「東西の木のそばのベンチと、北のステージにつながる広い芝生は、このまま残したいです。今回テーブルが入ったのは西側なので、南の武蔵野プレイス側にも、ベンチのそばにテーブルを置いて、みんなで集まって過ごせる場所にしてほしいです。」

