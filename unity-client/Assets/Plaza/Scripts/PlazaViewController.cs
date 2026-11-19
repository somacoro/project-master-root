using System;
using UnityEngine;

namespace Plaza
{
    /// <summary>
    /// 固定視点の切替（俯瞰 / 斜め3D）。自由カメラ操作は持たない。
    /// 視点は利用者が切り替えた時だけ変わり、提案・採否・再読込では変更しない。
    /// 両視点とも南側(−z)から北(+z)を向くため、画面右=+x の対応は維持される。
    /// </summary>
    public class PlazaViewController : MonoBehaviour
    {
        public enum ViewMode { TopDown, Oblique }

        [Serializable]
        public class ViewPreset
        {
            public string presetId;
            public bool orthographic;
            public float orthographicSize = 6.5f;
            public float fieldOfView = 50f;
            public Vector3 position;
            public Vector3 lookAt;
        }

        public Camera targetCamera;
        public const string PresetVersion = "views-v1";

        // 暫定値（doc/plan.md に記録）。広場 20m×10m 全体と左の操作パネルを考慮した構図
        public ViewPreset topDown = new ViewPreset
        {
            presetId = "topdown", orthographic = true, orthographicSize = 6.5f,
            position = new Vector3(7.5f, 30f, 5f), lookAt = new Vector3(7.5f, 0f, 5f),
        };
        public ViewPreset oblique = new ViewPreset
        {
            // 南側上空から北向き、俯角約39°。16:9 で広場の四隅が入る（4:3 では左右端が切れ得る）
            presetId = "oblique", orthographic = false, fieldOfView = 55f,
            position = new Vector3(9.5f, 11f, -8f), lookAt = new Vector3(9.5f, 0f, 5.5f),
        };
        [Tooltip("高さを読み取りやすくするため、影なしの平行光源に影を付ける")]
        public bool enableShadows = true;

        public ViewMode Mode { get; private set; } = ViewMode.TopDown;
        public event Action<ViewMode> Changed;

        void Awake()
        {
            if (targetCamera == null) targetCamera = Camera.main;
            if (enableShadows)
                foreach (var l in FindObjectsByType<Light>(FindObjectsSortMode.None))
                    if (l.type == LightType.Directional && l.shadows == LightShadows.None) l.shadows = LightShadows.Soft;
            Apply(Mode);
        }

        public ViewPreset Preset(ViewMode m) => m == ViewMode.TopDown ? topDown : oblique;

        public void SetMode(ViewMode m)
        {
            Mode = m;
            Apply(m);
            Changed?.Invoke(m);
        }

        public void Toggle() => SetMode(Mode == ViewMode.TopDown ? ViewMode.Oblique : ViewMode.TopDown);

        void Apply(ViewMode m)
        {
            if (targetCamera == null) return;
            var p = Preset(m);
            var t = targetCamera.transform;
            t.position = p.position;
            // 俯瞰は真下向きで画面上=+z となるよう up を +z に取る
            t.rotation = m == ViewMode.TopDown
                ? Quaternion.LookRotation(p.lookAt - p.position, Vector3.forward)
                : Quaternion.LookRotation(p.lookAt - p.position, Vector3.up);
            targetCamera.orthographic = p.orthographic;
            targetCamera.orthographicSize = p.orthographicSize;
            targetCamera.fieldOfView = p.fieldOfView;
            targetCamera.nearClipPlane = 0.3f;
            targetCamera.farClipPlane = 200f;
        }
    }
}
