using System;
using System.Collections;
using System.Collections.Generic;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.Networking;
using UnityEngine.SceneManagement;
using UnityEngine.TestTools;

namespace Plaza.Tests
{
    /// <summary>
    /// 段階5: 3条件を新規セッション（初期配置・学習状態・履歴をリセット）から一巡させる。
    /// 好み入力 → 関連編集 → 採用 → 曖昧要求 → プレビューへの訂正 → 撤回。
    /// 履歴LLMはサーバ側をモック設定（config/test_history_mock.json）で起動した場合のみ通る（MOCK表示、評価対象外）。
    /// サーバ未起動・履歴LLM未設定は失敗として扱う。
    /// </summary>
    public class PlazaConditionsFlowTest
    {
        static readonly string Url = Environment.GetEnvironmentVariable("PLAZA_SERVER_URL") ?? "http://127.0.0.1:8765";

        static IEnumerator WaitIdle(PlazaApp app)
        {
            float t = 0;
            yield return null;
            while (app.Busy && t < 20f) { t += Time.unscaledDeltaTime; yield return null; }
            Assert.IsFalse(app.Busy, "timeout: " + app.StatusText);
            yield return null;
        }

        static IEnumerator Say(PlazaApp app, string text)
        {
            app.Utterance = text;
            app.ProposeUtterance();
            yield return WaitIdle(app);
        }

        static Vector2 ScreenOf(Camera cam, string id)
        {
            var po = PlazaSceneIO.FindObjects()[id];
            return cam.WorldToScreenPoint(po.transform.position + Vector3.up * po.dimensionsM.y * 0.5f);
        }

        static IEnumerator ResetAndStart(PlazaApp current, string cond, bool participant, Action<PlazaApp> got)
        {
            current.SetServerUrl(Url);
            current.ResetAndStart(cond, "explicit_retained_delta", participant, "P00", "T1", "X");
            yield return null;
            yield return null;
            var app = UnityEngine.Object.FindFirstObjectByType<PlazaApp>();
            Assert.AreNotSame(current, app, "scene must be reloaded");
            yield return WaitIdle(app);
            Assert.IsNotNull(app.SessionId, app.StatusText);
            Assert.AreEqual(0, app.CommittedRevision);
            got(app);
        }

        [UnityTest]
        public IEnumerator ThreeConditionsFromFreshSessions()
        {
            using (var h = UnityWebRequest.Get(Url + "/health"))
            {
                h.timeout = 3;
                yield return h.SendWebRequest();
                if (h.result != UnityWebRequest.Result.Success)
                    Assert.Fail("Python server not running at " + Url + "（サーバ未起動は失敗として扱う）");
            }
            yield return SceneManager.LoadSceneAsync("PlazaMVP");
            yield return null;
            var app = UnityEngine.Object.FindFirstObjectByType<PlazaApp>();
            var setIds = new Dictionary<string, string>();
            var x0 = PlazaSceneIO.FindObjects()["bench-001"].transform.position;

            foreach (var cond in new[] { "no_preference", "explicit_state", "history_llm" })
            {
                PlazaApp a = null;
                yield return ResetAndStart(app, cond, false, x => a = x);
                app = a;
                var cam = app.viewCamera;
                Assert.AreEqual(cond, app.Research.selection_condition);
                Assert.AreEqual(x0, PlazaSceneIO.FindObjects()["bench-001"].transform.position, "初期配置に戻っている");
                Assert.AreEqual(0, app.Research.evidence.Length, "学習状態・履歴がリセットされている");

                yield return Say(app, "木陰が好き");
                Assert.AreEqual("knowledge_recorded", app.LastResponseStatus, app.StatusText);
                Assert.AreEqual("bench-001", app.PickAt(ScreenOf(cam, "bench-001")));
                yield return Say(app, "このベンチを木へ近づけて");
                Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, app.StatusText);
                app.SendFeedback("accept");
                yield return WaitIdle(app);
                Assert.AreEqual(1, app.CommittedRevision);
                if (cond == "explicit_state")
                {
                    Assert.Greater(app.Research.active_weights[0].value, 0f);
                }
                else
                {
                    Assert.AreEqual(0, app.Research.active_weights.Length, "この条件では重みを候補選択に使わない");
                    Assert.Greater(app.Research.Weight("explicit_retained_delta", "shade_proximity"), 0f, "比較専用では計算");
                }

                Assert.AreEqual("bench-002", app.PickAt(ScreenOf(cam, "bench-002")));
                yield return Say(app, "このベンチをいい感じに配置して");
                Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, app.StatusText);
                Assert.AreEqual(cond, app.LastProposal.selection_condition);
                setIds[cond] = app.LastProposal.candidate_set_id;
                var g1 = GameObject.Find("Preview_bench-002").transform.position;
                if (cond == "history_llm") StringAssert.Contains("履歴LLM", app.LastProposal.description);

                yield return Say(app, "もう少し木から離して");           // 直前の提案を基準にした訂正
                Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, app.StatusText);
                Assert.AreEqual(1, app.GhostCount);
                var g2 = GameObject.Find("Preview_bench-002").transform.position;
                Assert.AreNotEqual(g1, g2);

                yield return Say(app, "やっぱりやめて");                 // 撤回: 確定配置は r1 のまま
                Assert.AreEqual("withdrawn", app.LastResponseStatus, app.StatusText);
                Assert.AreEqual(PlazaApp.Phase.Idle, app.CurrentPhase);
                Assert.AreEqual(0, app.GhostCount);
                Assert.AreEqual(1, app.CommittedRevision);
            }
            Assert.AreEqual(setIds["no_preference"], setIds["explicit_state"], "同じ候補集合");
            Assert.AreEqual(setIds["no_preference"], setIds["history_llm"], "同じ候補集合");

            // 利用者モード: 研究者情報を隠し、条件名を含まない説明を表示
            PlazaApp b = null;
            yield return ResetAndStart(app, "explicit_state", true, x => b = x);
            Assert.IsFalse(b.ResearchPanelVisible);
            b.PickAt(ScreenOf(b.viewCamera, "bench-001"));
            yield return Say(b, "このベンチを木へ近づけて");
            StringAssert.Contains(b.LastProposal.description_neutral, b.StatusText);
            StringAssert.DoesNotContain("選好", b.StatusText);
            Debug.Log("[PlazaConditions] candidate_set_id " + string.Join(",", setIds.Values));
        }

        [UnityTest]
        public IEnumerator PilotTaskInParticipantMode()
        {
            using (var h = UnityWebRequest.Get(Url + "/health"))
            {
                h.timeout = 3;
                yield return h.SendWebRequest();
                if (h.result != UnityWebRequest.Result.Success)
                    Assert.Fail("Python server not running at " + Url + "（サーバ未起動は失敗として扱う）");
            }
            yield return SceneManager.LoadSceneAsync("PlazaMVP");
            yield return null;
            var app = UnityEngine.Object.FindFirstObjectByType<PlazaApp>();
            app.SetServerUrl(Url);
            app.ResetAndStart("explicit_state", "explicit_retained_delta", true, "R99", "T2", "C");
            yield return null;
            yield return null;
            app = UnityEngine.Object.FindFirstObjectByType<PlazaApp>();
            yield return WaitIdle(app);   // 課題取得
            yield return WaitIdle(app);   // セッション開始
            Assert.IsNotNull(app.Task, app.StatusText);
            Assert.AreEqual("T2", app.Task.task_id);
            Assert.Greater(app.Task.card_lines.Length, 0);
            Assert.IsNotNull(app.SessionId, app.StatusText);
            Assert.IsFalse(app.ResearchPanelVisible);
            var b1 = PlazaSceneIO.FindObjects()["bench-001"].transform.position;
            Assert.AreEqual(6.5f, b1.x, 1e-4f);                        // 課題の初期配置が適用されている
            var cam = app.viewCamera;
            yield return Say(app, "中央の余白が好き");
            Assert.AreEqual("bench-001", app.PickAt(ScreenOf(cam, "bench-001")));
            yield return Say(app, "このベンチで中央を空けて");
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, app.StatusText);
            app.SendFeedback("accept");
            yield return WaitIdle(app);
            Assert.AreEqual("bench-002", app.PickAt(ScreenOf(cam, "bench-002")));
            yield return Say(app, "このベンチをいい感じに配置して");
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, app.StatusText);
            app.SendFeedback("accept");
            yield return WaitIdle(app);
            Assert.AreEqual(2, app.CommittedRevision, app.StatusText);
        }
    }
}
