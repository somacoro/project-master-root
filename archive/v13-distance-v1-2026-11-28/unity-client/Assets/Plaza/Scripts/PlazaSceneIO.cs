using System.Collections.Generic;
using UnityEngine;

namespace Plaza
{
    /// <summary>GameObject と SceneDto の相互変換（SceneAdapter の最小版）。</summary>
    public static class PlazaSceneIO
    {
        public static Dictionary<string, PlazaObject> FindObjects()
        {
            var map = new Dictionary<string, PlazaObject>();
            foreach (var o in Object.FindObjectsByType<PlazaObject>(FindObjectsSortMode.None))
                map[o.objectId] = o;
            return map;
        }

        public static SceneDto Collect()
        {
            var list = new List<ObjectDto>();
            foreach (var o in FindObjects().Values)
            {
                var p = o.transform.position;
                list.Add(new ObjectDto
                {
                    object_id = o.objectId,
                    type_id = o.typeId,
                    position_m = new Vec3Dto { x = p.x, y = 0f, z = p.z },
                    yaw_deg = o.transform.eulerAngles.y,
                    dimensions_m = new Vec3Dto { x = o.dimensionsM.x, y = o.dimensionsM.y, z = o.dimensionsM.z },
                });
            }
            list.Sort((a, b) => string.CompareOrdinal(a.object_id, b.object_id));
            return new SceneDto { objects = list.ToArray() };
        }

        public static void PlaceTransform(Transform t, ObjectDto o)
        {
            t.position = new Vector3(o.position_m.x, 0f, o.position_m.z);
            t.rotation = Quaternion.Euler(0f, o.yaw_deg, 0f);  // yaw=0:+z, yaw=90:+x
        }

        /// <summary>確定シーンを表示へ反映。未知IDは警告のみ（追加・削除は後続）。</summary>
        public static int Apply(SceneDto scene)
        {
            var map = FindObjects();
            int n = 0;
            foreach (var o in scene.objects)
            {
                if (map.TryGetValue(o.object_id, out var po)) { PlaceTransform(po.transform, o); n++; }
                else Debug.LogWarning($"[Plaza] Unity側に存在しないID: {o.object_id}");
            }
            return n;
        }
    }
}
