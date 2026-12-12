using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;
using SolidWorks.Interop.sldworks;

namespace VPipeRobotSolidWorks
{
    internal static class VerifyMechanicalPreparation
    {
        private static bool LocalPart(string root, string path)
        {
            return !String.IsNullOrEmpty(path) && File.Exists(path) && Path.GetFullPath(path).StartsWith(
                Path.Combine(root, "parts") + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase);
        }

        private static List<object> Interferences(AssemblyDoc assembly)
        {
            var rows = new List<object>();
            var manager = assembly.InterferenceDetectionManager;
            try
            {
                manager.TreatCoincidenceAsInterference = false;
                manager.IgnoreHiddenBodies = false;
                manager.ShowIgnoredInterferences = true;
                manager.IncludeMultibodyPartInterferences = true;
                manager.UseTransform = true;
                foreach (Interference hit in manager.GetInterferences() as object[] ?? new object[0])
                    if (hit.Volume * 1e9 > 1e-5)
                        rows.Add(new { names = ((object[])hit.Components).Cast<Component2>().Select(c => c.Name2).ToArray(),
                            volume_mm3 = hit.Volume * 1e9 });
                return rows;
            }
            finally { manager.Done(); }
        }

        private static object Audit(SldWorks app, string root, string path, bool measure, out bool passed)
        {
            int type = path.EndsWith(".SLDDRW", StringComparison.OrdinalIgnoreCase) ? 3 : 2;
            int error = 0, warning = 0;
            var model = app.OpenDoc6(path, type, 3, "", ref error, ref warning) as ModelDoc2;
            if (model == null || error != 0)
                throw new InvalidOperationException("Could not read-only reopen " + path + " " + error);
            try
            {
                bool rebuilt = model.ForceRebuild3(false);
                var invalidRefs = new List<string>();
                var hits = new List<object>();
                int active = 0, views = 0, mates = 0, suppressed = 0;
                if (type == 2)
                {
                    var assembly = (AssemblyDoc)model;
                    foreach (Component2 part in ((object[])assembly.GetComponents(false)).Cast<Component2>())
                    {
                        if (part.GetSuppression() == 0)
                        {
                            // Resolution is verified without persisting a state change.
                            try
                            {
                                part.SetSuppression2(2);
                                var reference = part.GetModelDoc2() as ModelDoc2;
                                if (reference == null || !LocalPart(root, reference.GetPathName()))
                                    invalidRefs.Add(part.Name2);
                                suppressed++;
                            }
                            finally
                            {
                                part.SetSuppression2(0);
                                if (part.GetSuppression() != 0)
                                    throw new InvalidOperationException("Could not restore " + part.Name2);
                            }
                            continue;
                        }
                        var loaded = part.GetModelDoc2() as ModelDoc2;
                        if (loaded == null || !LocalPart(root, loaded.GetPathName())) invalidRefs.Add(part.Name2);
                        active++;
                    }
                    for (Feature group = model.FirstFeature() as Feature; group != null; group = group.GetNextFeature() as Feature)
                        if (group.GetTypeName2() == "MateGroup")
                            for (Feature f = group.GetFirstSubFeature() as Feature; f != null; f = f.GetNextSubFeature() as Feature)
                                if (f.GetSpecificFeature2() is Mate2) mates++;
                    if (measure) hits = Interferences(assembly);
                }
                else
                {
                    var drawing = (DrawingDoc)model;
                    for (View v = drawing.GetFirstView() as View; v != null; v = v.GetNextView() as View)
                    {
                        var reference = v.ReferencedDocument as ModelDoc2;
                        if (reference == null) continue;
                        views++;
                        if (!LocalPart(root, reference.GetPathName())) invalidRefs.Add(v.Name);
                    }
                    if (views != 3) invalidRefs.Add("Expected three resolved drawing views");
                }
                string file = Path.GetFileName(path);
                bool needsMates = file.Contains("Motion") || file.Contains("Lock_Installed");
                bool requiredMates = !needsMates || mates == 83;
                passed = rebuilt && requiredMates && invalidRefs.Count == 0 && hits.Count == 0;
                Console.WriteLine(file + " rebuild=" + rebuilt + " mates=" + mates + " active=" + active +
                    " hits=" + hits.Count + " external_refs=" + invalidRefs.Count + " views=" + views);
                return new {
                    file = path.Substring(root.Length + 1).Replace(Path.DirectorySeparatorChar, '/'),
                    rebuild_passed = rebuilt, open_warning = warning, active_components = active,
                    native_mates = mates, expected_mates_present = requiredMates,
                    suppressed_references_test_loaded = suppressed, drawing_views = views,
                    interferences_checked = type == 2 && measure, interferences = hits, invalid_references = invalidRefs
                };
            }
            finally { app.CloseDoc(model.GetTitle()); }
        }

        [STAThread]
        public static int Main(string[] args)
        {
            try
            {
                if (args.Length < 1 || args.Length > 3)
                    throw new ArgumentException("Usage: VerifyMechanicalPreparation <independent model folder> [--references-only | --drawing <filename>]");
                string root = Path.GetFullPath(args[0]);
                bool oneDrawing = args.Length == 3 && args[1] == "--drawing";
                bool referencesOnly = args.Length == 2 && args[1] == "--references-only";
                if (args.Length > 1 && !oneDrawing && !referencesOnly)
                    throw new ArgumentException("Unknown verification mode");
                var app = (SldWorks)Activator.CreateInstance(Type.GetTypeFromProgID("SldWorks.Application.34"));
                var files = Directory.GetFiles(root, "*.SLDASM").Concat(Directory.GetFiles(root, "*.SLDDRW", SearchOption.AllDirectories)).OrderBy(f => f).ToArray();
                if (oneDrawing)
                    files = files.Where(f => f.EndsWith(".SLDDRW", StringComparison.OrdinalIgnoreCase)
                                             && Path.GetFileName(f).Equals(args[2], StringComparison.OrdinalIgnoreCase)).ToArray();
                if (files.Length == 0) throw new InvalidOperationException("No native assemblies or drawings found");
                bool all = true;
                var evidence = new List<object>();
                foreach (string path in files)
                {
                    bool passed;
                    evidence.Add(Audit(app, root, path, !referencesOnly && !oneDrawing, out passed));
                    all &= passed;
                }
                string report = oneDrawing ? "native_drawing_reopen.json" :
                    referencesOnly ? "native_copy_reopen.json" : "native_geometry_validation.json";
                File.WriteAllText(Path.Combine(root, report),
                    new JavaScriptSerializer { MaxJsonLength = 10000000 }.Serialize(new { passed = all, files = evidence }));
                return all ? 0 : 2;
            }
            catch (Exception ex) { Console.Error.WriteLine(ex); return 1; }
        }
    }
}
