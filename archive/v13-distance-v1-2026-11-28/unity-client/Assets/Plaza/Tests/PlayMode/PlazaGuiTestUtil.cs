using System.Collections;
using System.Collections.Generic;
using NUnit.Framework;
using UnityEngine;

namespace Plaza.Tests
{
    /// <summary>実際に描かれた IMGUI のボタンを調べ、有効なときだけ押す。</summary>
    public static class PlazaGuiTestUtil
    {
        public static IEnumerator Redraw(PlazaApp app)
        {
            int from = app.DrawnFrame;
            for (int i = 0; i < 120 && app.DrawnFrame <= from; i++) yield return null;
            Assert.Greater(app.DrawnFrame, from, "OnGUI の描画が行われていない（この環境では画面のボタンを確認できない）");
        }

        public static bool Drawn(PlazaApp app, string id) => app.TryGetButton(id, out _);

        public static bool Enabled(PlazaApp app, string id)
        {
            return app.TryGetButton(id, out var b) && b.enabled;
        }

        /// <summary>期待する有効・無効・非表示を、直前に描かれた画面で確かめる。書式: "send+ accept- recover0"（0=描かれていない）。</summary>
        public static IEnumerator Expect(PlazaApp app, string spec, string when)
        {
            yield return Redraw(app);
            var seen = new List<string>();
            foreach (var t in spec.Split(' '))
            {
                var id = t.Substring(0, t.Length - 1);
                seen.Add(id + (!Drawn(app, id) ? "0" : Enabled(app, id) ? "+" : "-"));
            }
            Assert.AreEqual(spec, string.Join(" ", seen), when + " / " + app.CurrentPhase + " / " + app.StatusText);
        }

        public static void Resolution()
        {
#if UNITY_EDITOR
            UnityEditor.PlayModeWindow.SetCustomRenderingResolution(1400, 1000, "PlazaGuiTest");
#endif
        }

        /// <summary>
        /// 次に描かれるときに押す。無効・非表示なら何も起きない（画面の有効状態を通る。OS のマウス入力ではない）。
        /// バッチモードではゲーム画面へマウスイベントを届けられないため。実際のクリックは人の確認項目。
        /// </summary>
        public static IEnumerator Click(PlazaApp app, string id)
        {
            app.RequestPress(id);
            yield return Redraw(app);
            if (app.PressPending) app.RequestPress(null);       // 描かれていないボタン
            yield return null;
        }
    }
}
