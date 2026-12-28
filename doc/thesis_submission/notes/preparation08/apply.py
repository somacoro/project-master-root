"""差し替え原稿案を，原稿の写しに組み込む（提出原稿そのものには使わない）．
使い方: 写しの thesis_submission で  python3 notes/preparation08/apply.py v28 cut1 [v29] [cut2] ...
  v28  : 必要条件を与えない対話（3.1節の限定，5.5・6.5節），第7・8章の差し替え
  v29  : 結果待ちの4.6・6.6節と，第2・4・5・7・8章の差し替え（数値は【　】のまま）
  v29d : 結果待ちの6.7節（第3段階の対話．数値は【　】のまま）
  flow : 4.6節に処理図を加える（標準では入れない）
  cut1 : 5.2節末，5.4節，6.4節後半，第7・8章の圧縮
  cut2 : 4.2節の導出と6.3節の集約設定の説明の圧縮
  cut3 : 6.3節の集約設定の表と説明を付録へ移し，6.5節の折れ線図を文章だけにする
  cut4 : 5.1・6.1節の補足検証60発話の詳細を付録へ移す
  cut5 : 2.5節の表2.1を外す（第2章のページ数は変わらない）
  cut6 : 5.2節の候補集合と基準案，5.3節の生成と照合の設定の細部を付録へ移す
  cut7 : 第4〜8章の細部を短くし，6.1・6.3節の一部を付録へ移す（v29 を載せて55ページに収める場合だけ使う）
  cut8 : 6.4節の受容判定の照合を付録へ移す（v29d を載せて55ページに収める場合に使う）
  cut9 : 6.6節の段階別の第一候補の表を付録へ移す（同上．本文には二人の希望の変化の表を残す）
"""
import os,sys
if os.path.isdir('releases'): sys.exit('提出原稿の作業場所では実行しない．releases を除いた写しで実行する．')
mode=set(sys.argv[1:]); P='notes/preparation08/'
rd=lambda f: open(f,encoding='utf-8').read()
def wr(f,s): open(f,'w',encoding='utf-8').write(s)
def rep(s,a,b):
    assert s.count(a)==1,(s.count(a),a[:50]); return s.replace(a,b)
def between(s,a,b,new):
    i=s.index(a); j=s.index(b,i) if b else len(s); return s[:i]+new+s[j:]
def parts(f):
    seg={x.split('----',1)[0].strip():x.split('\n',1)[1].strip() for x in rd(P+f).split('% ---- ')[1:]}
    return lambda k:next(v for n,v in seg.items() if n.startswith(k))
part=parts('v28_discussion.tex'); part29=parts('v29_discussion.tex')
c={k:rd('chapters/'+k+'.tex') for k in ['02_related','03_problem','04_method','05_design','design_control','06_results','results_control','results_dialogue','results_sensitivity','07_discussion','08_conclusion']}
if 'cut1' in mode:
    c['design_control']=between(c['design_control'],'候補を点検して希望，基準案，閾値を調整し',None,rd(P+'cut_control.tex'))
    c['05_design']=between(c['05_design'],'\\subsection{対話履歴を固定した再評価}',None,rd(P+'replay_design.tex'))
    c['results_dialogue']=between(c['results_dialogue'],'図\\ref{fig:move}の右に，第5案への応答',None,rd(P+'replay_results.tex'))
    q=c['07_discussion']
    # 6.2節と同じ数値を繰り返す段落と，6.3節の表注で足りる段落を除く
    q=between(q,'PAが増席を優先した6発話では，Aでも','本人の重点は三方式とも14発話中','')
    q=between(q,'表\\ref{tab:control-opportunity}の8/11人時点は','同じ3席でも，尺度上の変化は','')
    # 対処の方針は，v28の段落（希望が反映されない三つの理由）に一本化する
    if 'v28' in mode:
        q=between(q,'希望が反映されない理由に応じて，履歴3の','推定した重みが本人の選好に近いかは','')
    q=between(q,'反復2のBの第2案から，既存の置き場で2編集までに限ると','\\subsection{合意形成支援としての','反復2のBの第2案では，置き場か編集数を広げると三つの希望がそろった．希望を緩めるよう求める前に，生成規則の制約を確かめる意義がある．\n\n')
    q=rep(q,'後者でG3は相手の求める移動と自分の望む集まりやすさを組み合わせて提案したが，その案は提示されず，譲歩と分類された発話もなかった．','後者でG3は二人の希望を組み合わせて提案したが，その案は提示されなかった．')
    c['07_discussion']=q
    k=c['08_conclusion']
    k=rep(k,'東の木の近くの席を優先した2発話では，その席は9席のまま，相手が求める総座席数が増えた．','')
    k=rep(k,'最大不満に厳密な値を使うと等重みとベイズ更新の選択差は消えた．','')
    k=rep(k,'後者で移動と座席の確保を両立した案は，事後に選び直した未提示案であり，受容は判断できない．','')
    c['08_conclusion']=k
if 'cut2' in mode:
    c['04_method']=between(c['04_method'],'この例でBとEの値が近い理由を','\\subsection{配置の測定',rd(P+'cut_weight.tex')+'\n')
    q=c['results_sensitivity']
    q=between(q,'L字型の36発話のうち21発話では','\\begin{table}','L字型の36発話のうち，三方式で重みと評価範囲が共通の21発話では方式間の差は生じない．残る15発話について，保存した重みと評価範囲で全340候補を再計算した．\n\n')
    q=between(q,'{\\clubpenalty=10000\n方式間の選択差の件数は',None,'厳密な最大値を使うと，元の8発話でAは案$y$，Eは案$x$のまま，Bだけが$x$から$y$に替わった．人工履歴の36表では，どの設定でも各方式の最上位群が保たれた．\n')
    c['results_sensitivity']=q
app=''
extra=''
if 'cut7' in mode:
    c['04_method']=rep(c['04_method'],'編集費用と同点処理も用いるため，第一候補の一致から効用最大の候補群や全体の順位の一致は導けない．本人が実際に選んだ案とも区別する．','')
    c['04_method']=rep(c['04_method'],'例えば，ベンチを1台動かしてもう1台追加することはできるが，さらに芝生を広げるには次の提案が必要である．','')
    c['04_method']=rep(c['04_method'],'ベンチの追加と移動を1回ずつ行うため，編集費用は0.0002である．式\\eqref{eq:method-order}の第3成分は約0.8661となる．','ベンチの追加と移動が1回ずつで編集費用は0.0002となり，式\\eqref{eq:method-order}の第3成分は約0.8661である．')
    c['04_method']=rep(c['04_method'],'人物別の寄与を調べる．この分析では操作目標を設けず，単独の第一候補も求める．','人物別の寄与を調べる．操作目標は設けず，単独の第一候補も求める．')
    c['05_design']=rep(c['05_design'],'選択が分かれた発話数と，異なる配置の組の数を区別する．','')
    c['05_design']=rep(c['05_design'],'反応を扱う新規10発話と開発例3発話では，相手の受容を仮定した終了判定も比較した．','')
    q=c['04_method']; i=q.index('既存のベンチをいったん除き，木を残し，'); j=q.index('\n\n',i)+2
    old=q[i:j]; m='各人の希望とは独立に，L字型広場で12か所，'; assert m in old
    extra+='ベンチの置き場は，次の手順で選んだ．'+old[:old.index(m)].strip()+'\n\n'
    c['04_method']=q[:i]+'これらのうち，ベンチ本体と正面の余地が確保できる位置を，木の近さや東西の別などで分けた範囲に偏らないように選ぶ（手順は付録に示す）．'+old[old.index(m):]+q[j:]
    q=c['05_design']
    a='東側とは，敷地の西端を$x=0$とするとき，ベンチの中心が$x>16$\\,mにある範囲である．'
    q=rep(q,a,''); extra+='L字型広場の'+a
    i=q.index('さらに，同じ更新前の記録に期待した情報と抽出結果を別々に適用し，'); j=q.index('\n\n',i)
    extra+='発話の抽出結果の照合では，'+q[i+len('さらに，'):j]+'\n\n'
    q=q[:i]+'さらに，更新後の記録，当該巡と次巡の重み，操作目標，反応の判定を，期待した情報を与えた場合と比べた．'+q[j:]
    a='36発話のうち20発話では，同じ巡にPBの「中央にも座席がほしいです」という発話が先行した．この敷地には中央の定義がないため，この希望は保留され，効用の計算には入らなかった．'
    q=rep(q,a,''); extra+=a+'\n\n'
    q=between(q,'事前に定めた条件では中央の席が保留となり，','PAの2項目は等重みに固定し，','残る2項目で比較なしと両方向の優先の3通りを，席の希望を加えた3項目で，循環する比較も含む27通りを調べた．')
    q=rep(q,'温度，\\texttt{top\\_p}，乱数シードは指定しなかった．発話，話者と案の識別子','発話，話者と案の識別子')
    b='主評価と確認の区別は送信前に決め，順序を入れ替えたため22発話では確認が先になった．'
    q=rep(q,b,''); extra+='発話の抽出では，温度，\\texttt{top\\_p}，乱数シードを指定しなかった．'+b
    c['05_design']=q
    q=c['05_design']; i=q.index('ほかに，比較を含めない履歴，前者の優先を逆にした履歴'); j=q.index('一部で編集の適用に失敗したため',i)
    extra+='開発用の人工履歴では，'+q[i:j]+'\n\n'; q=q[:i]+'ほかに，比較の有無，向き，持続期間などを変えた履歴を加え，計14組で調べた．'+q[j:]
    a='共有した初発は一度だけ数え，同じ発話の複数の特徴は併記した．'
    q=rep(q,a,''); extra+='公開発話の特徴を数えるとき，'+a+'\n\n'; c['05_design']=q
    q=c['design_control']; i=q.index('条件固定後に，評価用の注釈本文を'); j=q.index('\n\n',i)
    c['design_control']=q[:i].rstrip()+q[j:]; e_control='統制比較では，'+q[i:j]+'\n\n'
    a='出力の上限は，本人役，発話の解釈，FHの順に1,000，4,000，1,500トークンとした．'
    v=rd(P+'v28_design.tex'); wr(P+'v28_design.tex',rep(v,a,'')); extra+=e_control+'必要条件を与えない対話実験で，'+a+'\n\n'
    q=c['06_results']; i=q.index('「芝生を、前の案と同じ形に戻してほしいです」では'); j=q.index('\n\n',i)+2
    extra+=q[i:j]; c['06_results']=q[:i]+q[j:]
    q=c['results_control']; i=q.index('両集合・全方式に共通する8人時点を事後に調べると'); j=q.index('重点を特定した15人時点では',i)
    extra+='\n統制比較で，'+q[i:j]; c['results_control']=q[:i]+q[j:]
    q=c['07_discussion']
    q=between(q,'本人の重点は三方式とも14発話中','式\\eqref{eq:aggregation-gap}で平均不満を固定すると','')
    c['07_discussion']=q
    k=c['08_conclusion']
    k=rep(k,'このとき基準案の芝生を保ち，二人の重点である屋根下の席と総座席数をともに増やす案もあったが，三方式とも芝生の拡大や新植による利益を高く評価し，増席案を選ばなかった．','このとき二人の重点をともに改善する案もあったが，三方式とも芝生の拡大や新植による利益を高く評価した．')
    k=rep(k,'最終案への双方の受容は事後AI照合で5対話に認められたが，双方の受容による自動終了も，重み更新に使える比較の記録もなかった．','重み更新に使える比較の記録はなかった．')
    c['08_conclusion']=k
if 'cut4' in mode:
    c['05_design']=between(c['05_design'],'補足検証では新植や屋根に対応した指示文と','\\subsection','補足検証では，新植や屋根を含む別の60発話を同じ生成設定で各1回処理した．期待値の作り方と記録の調べ方は付録に示す．\n\n')
    q=c['06_results']; i=q.index('記録が欠けた2例のうち，'); j=q.index('\\subsection',i); m=q.index('補足検証の60発話では，'); body=q[m:j]
    app=rd(P+'cut_extract.tex')+body.split('解釈が期待と一致した．',1)[1]
    c['06_results']=q[:m]+'補足検証の60発話では，検証用46発話中38発話，開発例14発話中12発話で解釈が期待と一致した．記録が欠けた例は付録に示す．\n\n'+q[j:]
if 'cut6' in mode:
    app+=rd(P+'cut_settings.tex')
    q=c['design_control']
    q=between(q,'第0巡は初期配置を基準とし，','各集合でAとB，BとEを比べ，','第0巡は初期配置，第1巡は中央の芝生441\\,m$^2$と6席，第2巡は9席と西側の木1本を加えた配置を基準とし，各巡の選択は引き継がない．候補は，ベンチ，木，屋根，テーブル，ステージの置き場と芝生の形から作る．基本集合は巡ごとに8,295～16,150件，ベンチの置き場と芝生の形を増やした拡張集合は19,217～51,075件である．測り方と尺度は付録に示す．\n\n')
    c['design_control']=q
    q=c['05_design']
    q=between(q,'本人役の出力は最大1,000トークンのJSON形式とし，','同じ二役でAとBの対話を一組とし，','抽出器には公開情報だけを文字で与え，私的条件や自己申告は配置選択と終了判定に渡さない．出力の設定は付録に示す．\n\n')
    q=rep(q,'通信の一時的な失敗と出力形式の失敗は一度だけ再試行し，なお失敗すれば欠測とした．','')
    q=between(q,'別に，実行前に定めた基準に従い，','二人の受容が初めてそろった案と最終案の','別に，実行前に定めた基準に従い，Claudeが公開発話と案の変更点を事後に照合した．方式名，抽出結果，実行時の判定，私的条件は伏せた．人手による正解付けはない．基準の詳細は付録に示す．\n\n')
    c['05_design']=q
if 'cut5' in mode:
    q=c['02_related']; i=q.index('\\begin{table}',q.index('\\label{sec:position}') if '\\label{sec:position}' in q else 0)
    i=q.rindex('\\begin{table}',0,q.index('\\label{tab:position}')); j=q.index('\\end{table}',i)+len('\\end{table}')
    c['02_related']=rep(q[:i].rstrip()+'\n\n'+q[j:].lstrip(),'複数人の選好を扱う方法を表\\ref{tab:position}に示す．','')
if 'cut3' in mode:
    app+=('\\subsection*{集約設定の事後比較}\n\n' if app else '')+c['results_sensitivity'].replace('最後に，人物間の集約に','人物間の集約に',1)
    c['results_sensitivity']='最後に，人物間の集約に用いる最大不満の近似を替えて選択を事後に調べた（付録の表\\ref{tab:aggregation-sensitivity}）．L字型で厳密な最大値を使うと，元の8発話でAとBの選択差は消え，Bだけが案$x$から$y$に替わった．人工履歴では，どの設定でも各方式の最上位群が保たれた．\n'
    r=rd(P+'v28_results.tex'); r=rep(r,'\\input{'+P+'v28_crossing}\n\n',''); r=rep(r,'図\\ref{fig:open-crossing}では，相手が求め続けた項目を改善する最上位の候補と選択案とで，集約値と編集費用の和を比べた．','相手が求め続けた項目を改善する最上位の候補と選択案とで，集約値と編集費用の和も比べた．'); wr(P+'v28_results.tex',r)
if 'cut8' in mode:
    q=c['results_dialogue']; i=q.index('120件の反応のうち'); j=q.index('双方の受容がそろわなかった反復2のB',i)
    extra+='\n必要条件を与えた対話実験で，'+q[i:j]
    c['results_dialogue']=q[:i]+'実行時に受容と判定したのは，事後のAI照合による受容92件のうち38件だった．見逃した54件の多くは，既出の希望や将来の変更への言及を伴う賛成であった．これらを区別して再評価すると，見逃しは16件に減った（内訳は付録に示す）．\n\n'+q[j:]
tail=''
if 'cut9' in mode:
    q=rd(P+'v29_results.tex'); i=q.rindex('\\begin{table}',0,q.index('\\label{tab:update-choice}')); j=q.index('\\end{table}',i)+len('\\end{table}')
    tail='\n\n\\subsection*{選び直しの段階別の結果}\n\n\\ref{sec:res-update}節の各時点の第一候補を表\\ref{tab:update-choice}に示す．\n\n'+q[i:j]+'\n'
    wr(P+'v29_results.tex',q[:i]+q[j:].lstrip())
if extra: app='\\subsection*{発話の抽出と配置選択の補足}\n\n'+extra.strip()+'\n\n'+app
if 'cut3' in mode and 'cut7' in mode:
    # 付録を3ページに収める（本文と表に同じ内容がある文と，言い回しだけを短くする）
    import re
    app=re.sub('人工履歴の36表では，どの設定でも各方式の最上位群が保たれた．','',app)
    for a,b in [('抽出器には公開情報を文字で与え，画像は渡さなかった．','抽出器に画像は渡さなかった．'),('三方式の第一候補が保存値と一致することを確かめた．','三方式の第一候補が保存値と一致した．'),('西側の木1本を加えた配置である．','西側の木1本を加えた．'),('この敷地には中央の定義がないため，この希望は保留され，効用の計算には入らなかった．','中央の定義がないため希望は保留され，効用に入らなかった．'),('順に1,000，4,000，1,500トークンとした．','順に1,000，4,000，1,500トークンである．')]: app=rep(app,a,b)
if app:
    c['app_detail']='\\Appendix[付録　'+('実験の補足' if 'cut4' in mode or 'cut6' in mode else '集約設定の事後比較')+']\n'+app+tail
    m=rd('main.tex'); wr('main.tex',rep(m,'\\bibliography{references}\n\\clearpage\n','\\bibliography{references}\n\\clearpage\n\\input{chapters/app_detail}\n\\clearpage\n'))
if 'v28' in mode:
    # 3.1節: 必要条件を与える実験と与えない実験を分ける
    c['03_problem']=rep(c['03_problem'],'本論文で扱う対話実験では，本人役に自分の理想と必要条件を与える．支援側は','本人役には自分の理想を与え，\\ref{sec:design-open}節の実験を除いて必要条件も与える．支援側は')
    c['05_design']=rep(c['05_design'],'RQ2，3\\newline 再評価 &','RQ2，3\\newline 条件なし対話 & 境南の班別案を参考にした二役の2組，必要条件なし & 全履歴LLM方式とBの提示案，反応，選択の理由 & 対話，選択 \\\\\nRQ2，3\\newline 再評価 &').rstrip('\n')+'\n\n\\input{'+P+'v28_design}\n'
    c['results_dialogue']=c['results_dialogue'].rstrip('\n')+'\n\n\\input{'+P+'v28_results}\n'
    q=c['07_discussion']
    row=rd(P+'v28_discussion.tex').split('% 必要条件を与えない対話 &')[1].split('\n')[0]
    q=rep(q,'開発用履歴の採点 &','必要条件を与えない対話 &'+row+'\n開発用履歴の採点 &')
    q=rep(q,'次に，競合する二案の評価を比べる．',part('[7.1節] 式')+'\n\n次に，競合する二案の評価を比べる．')
    q=rep(q,'作例のうち優先関係を含む新規14発話では',part('[7.2節]')+'\n\n作例のうち優先関係を含む新規14発話では')
    q=between(q,'6対話から分かるのは，必要な席数や',None,part('[7.3節]')+'\n')
    c['07_discussion']=q
    c['08_conclusion']=rep(c['08_conclusion'],'希望を両立する案が候補になければ',part('[8章]')+'\n\n希望を両立する案が候補になければ')
if 'v29' in mode:
    # 前の頁割りに合わせた手動改ページを外す（採用時に改めて調整する）
    c['04_method']=rep(c['04_method'],'\\clearpage\n','')
    c['results_dialogue']=c['results_dialogue'].replace('\\newpage\n','')
    c['04_method']=c['04_method'].rstrip('\n')+'\n\n\\input{'+P+'v29_method}\n'
    if 'flow' in mode:
        m=rd(P+'v29_method.tex'); wr(P+'v29_method.tex',rep(m,'候補での量を$f$，','\\input{'+P+'v29_flow}\n\n候補での量を$f$，'))
    # 結果によらず替える文（第2・4・5章）
    q=c['02_related']
    q=between(q,'そこで本研究では，要求の繰返しから重みを上げず','「中央が空くなら，今回は端の席でよい」',part29('[2.2節]'))
    q=rep(q,'そこで，重みの更新には本人の発話から得た項目間の比較だけを用いる．',part29('[2.3節]'))
    q=rep(q,'本研究は，発話で述べた項目間の比較から各人の重みを求め，',part29('[2.5節]'))
    c['02_related']=q
    c['04_method']=rep(c['04_method'],'本章は境南ふれあい広場公園の近似環境で本人役と対話した際の規則を基本とする．',part29('[4章冒頭]'))
    c['05_design']=rep(c['05_design'],'RQ2，3\\newline 再評価 &',part29('[5章 表5.1]')+'\nRQ2，3\\newline 再評価 &')
    # 結果を受けて書く文（第7・8章）
    v=part('[7.1節] 式'); c['07_discussion']=rep(c['07_discussion'],v,v+'\n\n'+part29('[7.1節]'))
    v=part('[8章]'); c['08_conclusion']=rep(c['08_conclusion'],v,v+'\n\n'+part29('[8章]'))
    c['results_dialogue']=c['results_dialogue'].rstrip('\n')+'\n\n\\input{'+P+'v29_results}\n'
if 'v29d' in mode:
    c['results_dialogue']=c['results_dialogue'].rstrip('\n')+'\n\n\\input{'+P+'v29_dialogue}\n'
for k,s in c.items(): wr('chapters/'+k+'.tex',s)
note='試し組版（提出原稿ではない'+('．【　】は結果待ち）' if 'v29' in mode else '）')
t=rd('settings.tex'); wr('settings.tex',t+'\\AddToHook{shipout/foreground}{\\put(25mm,-12mm){\\footnotesize\\textcolor{ochre}{'+note+'}}}\n')
