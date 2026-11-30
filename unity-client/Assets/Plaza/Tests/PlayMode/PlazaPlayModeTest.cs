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
    /// PlazaMVP シーンを Play し、PlazaApp の UI と同じメソッドで一巡を確認する。
    /// クリック入力と IMGUI の描画そのものは対象外。Python サーバ未起動なら失敗。
    /// 環境変数 PLAZA_SCREENSHOT_DIR があればカメラ画像を保存する。
    /// </summary>
    public class PlazaPlayModeTest
    {
        static readonly string Url = Environment.GetEnvironmentVariable("PLAZA_SERVER_URL") ?? "http://127.0.0.1:8765";

        static IEnumerator WaitIdle(PlazaApp app)
        {
            float t = 0;
            yield return null;
            while (app.Busy && t < 15f) { t += Time.unscaledDeltaTime; yield return null; }
            Assert.IsFalse(app.Busy, "timeout: " + app.StatusText);
            yield return null; // Destroy の反映
        }

        static void Shot(Camera cam, string name)
        {
            var dir = Environment.GetEnvironmentVariable("PLAZA_SCREENSHOT_DIR");
            if (string.IsNullOrEmpty(dir)) return;
            Directory.CreateDirectory(dir);
            var rt = new RenderTexture(1000, 500, 24);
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

        static float BenchX() => PlazaSceneIO.FindObjects()["bench-001"].transform.position.x;

        [UnityTest]
        public IEnumerator PreviewRejectAcceptLoop()
        {
            using (var h = UnityWebRequest.Get(Url + "/health"))
            {
                h.timeout = 3;
                yield return h.SendWebRequest();
                if (h.result != UnityWebRequest.Result.Success) Assert.Fail("Python server not running at " + Url + "（サーバ未起動は失敗として扱う）");
            }

            yield return SceneManager.LoadSceneAsync("PlazaMVP");
            yield return null;
            var app = UnityEngine.Object.FindFirstObjectByType<PlazaApp>();
            app.SetServerUrl(Url);
            Assert.IsNotNull(app);
            var cam = app.viewCamera;
            float x0 = BenchX();

            app.StartSession();
            yield return WaitIdle(app);
            Assert.IsNotNull(app.SessionId, app.StatusText);
            Assert.AreEqual(0, app.CommittedRevision);
            app.Select("bench-001");
            Shot(cam, "1_committed_selected");

            // 発話→プレビュー：確定表示は動かず、ゴーストのみ
            app.Utterance = "少し右へ動かして";
            app.ProposeUtterance();
            yield return WaitIdle(app);
            Assert.AreEqual(PlazaApp.Phase.Preview, app.CurrentPhase, app.StatusText);
            Assert.AreEqual(1, app.GhostCount);
            Assert.AreEqual(x0, BenchX(), 1e-4, "preview must not move committed object");
            var ghost = GameObject.Find("Preview_bench-001");
            Assert.IsNotNull(ghost);
            Assert.AreEqual(x0 + 1f, ghost.transform.position.x, 1e-4);
            Shot(cam, "2_preview_small_right");

            // 却下：ゴースト消去、確定表示・版は不変
            app.SendFeedback("reject");
            yield return WaitIdle(app);
            Assert.AreEqual(PlazaApp.Phase.Idle, app.CurrentPhase);
            Assert.AreEqual(0, app.GhostCount);
            Assert.IsNull(GameObject.Find("Preview_bench-001"));
            Assert.AreEqual(0, app.CommittedRevision);
            Assert.AreEqual(x0, BenchX(), 1e-4);
            Shot(cam, "3_after_reject");

            // 構造化 +x2m → 採用：確定表示が移動、版 +1
            app.ProposeStructured(2, 0);
            yield return WaitIdle(app);
            Assert.AreEqual(1, app.GhostCount, app.StatusText);
            Shot(cam, "4_preview_plus2");
            app.SendFeedback("accept");
            yield return WaitIdle(app);
            Assert.AreEqual(1, app.CommittedRevision, app.StatusText);
            Assert.AreEqual(0, app.GhostCount);
            Assert.AreEqual(x0 + 2f, BenchX(), 1e-4);
            Shot(cam, "5_after_accept");

            // 実行不能（木と重なる）→ 失敗表示、状態不変
            app.ProposeStructured(-2, 0);
            yield return WaitIdle(app);
            app.SendFeedback("accept");
            yield return WaitIdle(app);
            app.ProposeStructured(-4, 0);   // x=5 は木(4.5〜5.5)と重なる
            yield return WaitIdle(app);
            Assert.AreEqual("infeasible", app.LastErrorCode);
            StringAssert.Contains("条件を満たす案なし", app.StatusText);
            Assert.AreEqual(2, app.CommittedRevision);
            Assert.AreEqual(0, app.GhostCount);

            // 再読込で Python の確定状態と一致
            app.Resync();
            yield return WaitIdle(app);
            Assert.AreEqual(2, app.CommittedRevision);
            Assert.AreEqual(x0, BenchX(), 1e-4);
            Debug.Log("[PlazaPlayMode] final status: " + app.StatusText);
        }
    }
}
