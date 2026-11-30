using System;
using System.Collections;
using System.IO;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.Networking;
using UnityEngine.SceneManagement;
using UnityEngine.TestTools;

namespace Plaza.Tests
{
    /// <summary>
    /// Unity 上の選好学習デモ経路を PlazaApp 経由で確認する（モック解釈 mock-rule-v1）。
    ///   「木陰が好き」→記録のみ → bench-001「このベンチを木へ近づけて」→採用→重み更新
    ///   → bench-002「このベンチを動かして」の提案を、学習なし(no_update)の同じ手順と比較。
    /// Python サーバ未起動なら失敗。クリックは PickAt、ボタン押下は同じメソッドの直接呼び出し。
    /// </summary>
    public class PlazaLearningFlowTest
    {
        static readonly string Url = Environment.GetEnvironmentVariable("PLAZA_SERVER_URL") ?? "http://127.0.0.1:8765";
        const string Explicit = "explicit_retained_delta";

        static IEnumerator WaitIdle(PlazaApp app)
        {
            float t = 0;
            yield return null;
            while (app.Busy && t < 20f) { t += Time.unscaledDeltaTime; yield return null; }
            Assert.IsFalse(app.Busy, "timeout: " + app.StatusText);
            yield return null;
        }

        static void Shot(Camera cam, string name)
        {
            var dir = Environment.GetEnvironmentVariable("PLAZA_SCREENSHOT_DIR");
            if (string.IsNullOrEmpty(dir)) return;
            Directory.CreateDirectory(dir);
            var rt = new RenderTexture(1000, 560, 24);
            cam.targetTexture = rt;
            cam.Render();
            RenderTexture.active = rt;
            var tex = new Texture2D(rt.width, rt.height, TextureFormat.RGB24, false);
            tex.ReadPixels(new Rect(0, 0, rt.width, rt.height), 0, 0);
            tex.Apply();
            cam.targetTexture = null;
            RenderTexture.active = null;
            File.WriteAllBytes(Path.Combine(dir, name + ".png"), tex.EncodeToPNG());
            UnityEngine.Object.Destroy(rt);
        }

        static Vector2 ScreenOf(Camera cam, string id)
        {
            var po = PlazaSceneIO.FindObjects()[id];
            return cam.WorldToScreenPoint(po.transform.position + Vector3.up * po.dimensionsM.y * 0.5f);
        }

        static float DistToTree(Vector3 p)
        {
            var t = PlazaSceneIO.FindObjects()["tree-001"].transform.position;
            return Vector2.Distance(new Vector2(p.x, p.z), new Vector2(t.x, t.z));
        }

        static IEnumerator Say(PlazaApp app, string text)
        {
            app.Utterance = text;
            app.ProposeUtterance();
            yield return WaitIdle(app);
        }

        /// <summary>デモ手順を実行し、最後の「動かして」のゴースト位置を返す（却下して終える）。</summary>
        static IEnumerator Flow(string learner, Action<Vector3, PlazaApp> done, string shotPrefix)
        {
            yield return SceneManager.LoadSceneAsync("PlazaMVP");
            yield return null;
            var app = UnityEngine.Object.FindFirstObjectByType<PlazaApp>();
            app.SetServerUrl(Url);
            var cam = app.viewCamera;
            app.LearnerChoice = learner;
            app.StartSession();
            yield return WaitIdle(app);
            Assert.IsNotNull(app.SessionId, app.StatusText);
            Assert.AreEqual(learner, app.Research.active_learner_id);

            // 1) 好み単独: 記録のみ。配置・重み・版は不変
            var bench1Before = PlazaSceneIO.FindObjects()["bench-001"].transform.position;
            yield return Say(app, "木陰が好き");
            Assert.AreEqual("knowledge_recorded", app.LastResponseStatus, app.StatusText);
            Assert.AreEqual(0, app.CommittedRevision);
            Assert.AreEqual(PlazaApp.Phase.Idle, app.CurrentPhase);
            Assert.AreEqual(0, app.GhostCount);
            Assert.AreEqual(1, app.Research.evidence.Length);
            Assert.AreEqual("active", app.Research.evidence[0].status);
            foreach (var lid in new[] { "no_update", "no_separation", Explicit })
                Assert.AreEqual(0f, app.Research.Weight(lid, "shade_proximity"));

            // 2) 関連する編集: 画面座標で選択 → 提案（プレビュー中は重み不変）→ 採用で更新
            Assert.AreEqual("bench-001", app.PickAt(ScreenOf(cam, "bench-001")));
            yield return Say(app, "このベンチを木へ近づけて");
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, app.StatusText);
            Assert.AreEqual(1, app.GhostCount);
            Assert.AreEqual(bench1Before, PlazaSceneIO.FindObjects()["bench-001"].transform.position);
            Assert.IsTrue(app.Research.features[0].has_proposal);
            Assert.AreEqual(0f, app.Research.Weight(learner, "shade_proximity"));
            Shot(cam, shotPrefix + "_1_approach_preview");
            app.SendFeedback("accept");
            yield return WaitIdle(app);
            Assert.AreEqual(1, app.CommittedRevision, app.StatusText);
            Assert.Less(DistToTree(PlazaSceneIO.FindObjects()["bench-001"].transform.position), DistToTree(bench1Before) - 0.99f);
            // 影の学習器: 同じ採用記録での比較
            Assert.Greater(app.Research.Weight(Explicit, "shade_proximity"), 0f);
            Assert.AreEqual(0f, app.Research.Weight(Explicit, "central_openness"));   // 付随変化は加算しない
            Assert.AreEqual(0f, app.Research.Weight("no_update", "shade_proximity"));
            Assert.Greater(app.Research.Weight("no_separation", "central_openness"), 0f);
            if (learner == Explicit)
                StringAssert.Contains("ev001", string.Join("\n", app.Research.audit_lines));

            // 3) 後続の曖昧な要求: bench-002 を「動かして」
            Assert.AreEqual("bench-002", app.PickAt(ScreenOf(cam, "bench-002")));
            yield return Say(app, "このベンチを動かして");
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, app.StatusText);
            var ghost = GameObject.Find("Preview_bench-002");
            Assert.IsNotNull(ghost);
            var ghostPos = ghost.transform.position;
            Shot(cam, shotPrefix + "_2_followup_preview_topdown");
            app.view.SetMode(PlazaViewController.ViewMode.Oblique);
            Shot(cam, shotPrefix + "_3_followup_preview_oblique");
            app.view.SetMode(PlazaViewController.ViewMode.TopDown);

            // 却下: 版・重みは不変
            float wBefore = app.Research.Weight(learner, "shade_proximity");
            app.SendFeedback("reject");
            yield return WaitIdle(app);
            Assert.AreEqual(1, app.CommittedRevision);
            Assert.AreEqual(wBefore, app.Research.Weight(learner, "shade_proximity"));
            done(ghostPos, app);
        }

        [UnityTest]
        public IEnumerator PreferenceLearnedThenReflectedInFollowupProposal()
        {
            using (var h = UnityWebRequest.Get(Url + "/health"))
            {
                h.timeout = 3;
                yield return h.SendWebRequest();
                if (h.result != UnityWebRequest.Result.Success)
                    Assert.Fail("Python server not running at " + Url + "（サーバ未起動は失敗として扱う）");
            }
            Vector3 explicitGhost = default, noUpdateGhost = default;
            float explicitW = 0f;
            yield return Flow(Explicit, (g, app) => { explicitGhost = g; explicitW = app.Research.Weight(Explicit, "shade_proximity"); }, "explicit");
            yield return Flow("no_update", (g, app) => noUpdateGhost = g, "noupdate");

            float dExp = DistToTree(explicitGhost), dNone = DistToTree(noUpdateGhost);
            Debug.Log($"[PlazaLearning] w_shade(explicit)={explicitW:0.0000} followup bench-002 ghost: explicit={explicitGhost} d={dExp:0.00} / no_update={noUpdateGhost} d={dNone:0.00}");
            Assert.Greater(explicitW, 0f);
            Assert.Less(dExp, dNone - 1f, "learned shade preference should pull the ambiguous relocation toward the tree");
        }
    }
}
