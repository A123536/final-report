using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Web.Script.Serialization;
using SolidWorks.Interop.sldworks;
using SolidWorks.Interop.swconst;

namespace VPipeRobotSolidWorks
{
    internal sealed class BuildRevCControlBox
    {
        // Front Plane is Board1 XY, and the component side is Z=0. All design dimensions are mm.
        private const double Floor = -7.6, FloorBottom = -11.6, BoardBottom = -1.6, Rim = 47.4;
        private const double West = -105, East = 122, South = -21, North = 113, Wall = 3;
        private const double UsbWall = -8, UsbY = 56.4, LidThickness = 3;
        private const double TrayBottom = -2.6, TrayTop = 0.4;
        private const string AssemblyName = "V5_External_Control_Box_Board1_RevC";
        private const string Base = "V5_RevC_Box_Base";
        private const string Lid = "V5_RevC_Vented_Lid";
        private const string Board = "Board1_RevC_Envelope";
        private const string Spacer = "Board1_M3_Standoff_D6_H6";
        private const string Tray1 = "V5_MOD1_Removable_Tray";
        private const string Tray2 = "V5_MOD2_Removable_Tray";
        private const string Mod1 = "MOD1_Provisional_76x43x32";
        private const string Mod2 = "MOD2_Provisional_56x22x19";
        private const string Mini = "MiniF4_Socketed_Envelope";
        private const string Driver = "DRV8874_Socketed_Envelope";
        private const string Sink = "DRV8874_Heatsink_14x14x6_Envelope";
        private const string Cap = "C1_D10_H21_Envelope";
        private readonly SldWorks sw;
        private readonly string root, parts, review;
        private readonly List<string> ownedParts = new List<string>();
        private readonly Dictionary<string, object> sketchEvidence = new Dictionary<string, object>();
        private readonly List<Placement> placements = new List<Placement>();
        private ModelDoc2 model;
        private Feature front;

        private static readonly double[][] BoardHoles = Points(4, 4, 4, 88, 96, 88, 96, 4);
        private static readonly double[][] LidHoles = Points(-103, -19, -103, 111, 120, -19, 120, 111, -10, 37, -10, 76);
        private static readonly double[][] Tray1Holes = Points(-100.5, -3, -17.5, -3, -100.5, 23, -17.5, 23);
        private static readonly double[][] Tray2Holes = Points(-91, 79, -25, 79, -91, 106, -25, 106);
        private static readonly double[][] FootPoints = Points(-97, -13, -99, 101, 113, -13, 113, 105);
        private static readonly double[][] Anchors = Points(8,-14, 18,-14, 24,-14, 35,-14, 42,-14, 57,-14, 63,-14, 77,-14,
                                                           115,19, 115,33, 115,41, 115,55, 115,69, 115,83,
                                                           21,105, 35,105, 45,105, 59,105);

        private sealed class Port
        {
            public readonly string Name, Side;
            public readonly double X, Y, Opening, Low, High, Width, Depth, Height;
            public Port(string name, string side, double x, double y, double opening, double low, double high,
                        double width, double depth, double height)
            {
                Name = name; Side = side; X = x; Y = y; Opening = opening; Low = low; High = high;
                Width = width; Depth = depth; Height = height;
            }
        }

        private static readonly Port[] Ports = {
            new Port("USB_C", "left", 9.6, UsbY, 20, 2, 22, 0, 0, 0),
            new Port("U3_ENC1", "top", 28, 85.5, 12, -1, 11, 8, 5, 4.5),
            new Port("U4_ENC2", "top", 52, 85.5, 12, -1, 11, 8, 5, 4.5),
            new Port("U5_24V", "right", 94, 76, 12, -1, 14, 10.2, 8.6, 10),
            new Port("U6_12V", "right", 94, 62, 12, -1, 14, 10.2, 8.6, 10),
            new Port("U7_5V", "right", 94, 48, 12, -1, 14, 10.2, 8.6, 10),
            new Port("J4_MOTOR_IN", "right", 94, 26, 12, -1, 14, 10.2, 8.6, 10),
            new Port("CN1_SPI2", "bottom", 14, 7, 13, -1, 11, 10.5, 5, 4.5),
            new Port("J3_RS485", "bottom", 29.5, 7, 12, -1, 11, 9.3, 5, 4.5),
            new Port("J8_M1_OUT", "bottom", 49.5, 6.5, 15, -1, 14, 10.2, 8.6, 10),
            new Port("J9_M2_OUT", "bottom", 69.5, 6.5, 15, -1, 14, 10.2, 8.6, 10)
        };

        private sealed class Placement
        {
            public readonly string Key, Name;
            public readonly double X, Y, Z;
            public Placement(string key, string name, double x, double y, double z)
            {
                Key = key; Name = name; X = x; Y = y; Z = z;
            }
        }

        private static double M(double mm) { return mm * .001; }
        private static double[][] Points(params double[] xy)
        {
            return Enumerable.Range(0, xy.Length / 2).Select(i => new[] {xy[i*2], xy[i*2+1]}).ToArray();
        }

        private BuildRevCControlBox(SldWorks application, string directory)
        {
            sw = application;
            root = directory;
            parts = Path.Combine(root, "parts");
            review = Path.Combine(root, "review");
        }

        private string Part(string key) { return Path.Combine(parts, key + ".SLDPRT"); }
        private string AssemblyPath { get { return Path.Combine(root, AssemblyName + ".SLDASM"); } }

        private ModelDoc2 New(string template)
        {
            string path = Path.Combine(System.Environment.GetFolderPath(System.Environment.SpecialFolder.CommonApplicationData),
                                       "SOLIDWORKS", "SOLIDWORKS 2026", "templates", template);
            var created = sw.NewDocument(path, 0, 0, 0) as ModelDoc2;
            if (created == null) throw new InvalidOperationException("New document: " + path);
            return created;
        }

        private void Save(ModelDoc2 doc, string path)
        {
            doc.ClearSelection2(true);
            if (!doc.ForceRebuild3(false)) throw new InvalidOperationException("Rebuild: " + path);
            doc.ShowNamedView2("", (int)swStandardViews_e.swIsometricView);
            doc.ViewZoomtofit2();
            int error = 0, warning = 0;
            if (!doc.Extension.SaveAs(path, 0, 1, null, ref error, ref warning) || error != 0 || !File.Exists(path))
                throw new InvalidOperationException("Save failed: " + path + " " + error + "/" + warning);
        }

        private void PartFile(string name, double[] color, Action build)
        {
            Console.WriteLine("BUILD " + name);
            model = New("gb_part.prtdot");
            try
            {
                front = (Feature)model.FirstFeature();
                // First reference plane in the standard gb_part template is X-Y.
                while (front != null && front.GetTypeName2() != "RefPlane") front = (Feature)front.GetNextFeature();
                if (front == null) throw new InvalidOperationException("Front Plane missing");
                build();
                model.MaterialPropertyValues = new[] {color[0], color[1], color[2], .45, .8, .28, .38, 0.0, 0.0};
                var readColor = (double[])model.MaterialPropertyValues;
                if (Enumerable.Range(0, 3).Any(i => Math.Abs(color[i] - readColor[i]) > .005))
                    throw new InvalidOperationException("Part color readback: " + name);
                object[] bodies = (object[])((PartDoc)model).GetBodies2(0, false);
                if (bodies == null || bodies.Length != 1) throw new InvalidOperationException("Expected one solid: " + name);
                Save(model, Part(name));
            }
            finally { sw.CloseDoc(model.GetTitle()); model = null; }
        }

        private void Polygon(double[][] points)
        {
            var sk = model.SketchManager;
            for (int i = 0; i < points.Length; i++)
            {
                double[] a = points[i], b = points[(i + 1) % points.Length];
                if (sk.CreateLine(M(a[0]), M(a[1]), 0, M(b[0]), M(b[1]), 0) == null)
                    throw new InvalidOperationException("Sketch line");
            }
        }

        private void Rect(double x0, double x1, double y0, double y1)
        {
            Polygon(Points(x0, y0, x1, y0, x1, y1, x0, y1));
        }

        private void Circles(double diameter, params double[][] centers)
        {
            foreach (double[] p in centers)
                if (model.SketchManager.CreateCircleByRadius(M(p[0]), M(p[1]), 0, M(diameter / 2)) == null)
                    throw new InvalidOperationException("Sketch circle");
        }

        private void Extrude(string name, double low, double high, Action profile, bool cut = false, bool define = false)
        {
            model.ClearSelection2(true);
            if (!front.Select2(false, 0)) throw new InvalidOperationException("Select Front Plane");
            var sk = model.SketchManager;
            sk.InsertSketch(true);
            var active = (Sketch)sk.ActiveSketch;
            var sketchFeature = (Feature)active;
            sk.AddToDB = true;
            try { profile(); }
            finally { sk.AddToDB = false; }
            model.ClearSelection2(true);
            if (define)
            {
                // Axis-aligned outlines and circles. Relation flags omit Fix.
                sk.FullyDefineSketch(true, true, 1023, true, 1, null, 1, null, 1, 1);
                model.ClearSelection2(true);
            }
            sk.InsertSketch(true);
            sketchFeature.Name = name + "_Sketch";
            if (!sketchFeature.Select2(false, 0)) throw new InvalidOperationException("Select sketch " + name);
            var fm = model.FeatureManager;
            double depth = M(high - low);
            double offset = cut ? high : low;
            int start = offset == 0 ? 0 : (int)swStartConditions_e.swStartOffset;
            Feature feat = cut
                ? fm.FeatureCut4(true, false, false, 0, 0, depth, 0, false, false, false, false,
                    0, 0, false, false, false, false, false, true, true, false, false, false,
                    start, M(Math.Abs(offset)), offset < 0, false)
                : fm.FeatureExtrusion3(true, false, false, 0, 0, depth, 0, false, false, false, false,
                    0, 0, false, false, false, false, true, false, true, start, M(Math.Abs(offset)), offset < 0);
            if (feat == null) throw new InvalidOperationException("Extrude failed " + name);
            feat.Name = name;
        }

        private void Shape(string name, double[] rgb, double[] b)
        {
            PartFile(name, rgb, () => Extrude("Envelope", b[4], b[5], () => Rect(b[0], b[1], b[2], b[3])));
        }

        private static readonly double[] ShellColor = {.20,.28,.35};
        private static readonly double[] LidColor = {.31,.42,.50};
        private static readonly double[] MountColor = {.41,.60,.75};
        private static readonly double[] Metal = {.65,.68,.71};
        private static readonly double[] Green = {.16,.50,.26};
        private static readonly double[] Black = {.15,.17,.19};

        private void OuterProfile()
        {
            Polygon(Points(West-Wall,South-Wall, East+Wall,South-Wall, East+Wall,North+Wall, West-Wall,North+Wall,
                           West-Wall,71, UsbWall-Wall,71, UsbWall-Wall,42, West-Wall,42));
        }

        private void CavityProfile()
        {
            Polygon(Points(West,South, East,South, East,North, West,North, West,74, UsbWall,74, UsbWall,39, West,39));
        }

        private static double[] WallWindow(Port p)
        {
            double h = p.Opening / 2;
            if (p.Side == "right") return new[] {East-1,East+Wall+1,p.Y-h,p.Y+h};
            if (p.Side == "top") return new[] {p.X-h,p.X+h,North-1,North+Wall+1};
            if (p.Side == "bottom") return new[] {p.X-h,p.X+h,South-Wall-1,South+1};
            return new[] {UsbWall-Wall-1,UsbWall+1,p.Y-h,p.Y+h};
        }

        private void BuildShell()
        {
            PartFile(Base, ShellColor, () => {
                Extrude("Outer_shell_blank", FloorBottom, Rim, OuterProfile, define:true);
                Extrude("Main_cavity", Floor, Rim+1, CavityProfile, cut:true, define:true);
                // Pillars merge into the wall and are drilled from the lid seating face.
                Extrude("Six_lid_mount_posts", Floor, Rim, () => Circles(9, LidHoles));
                Extrude("Lid_M3_insert_pilots", Rim-7, Rim+1, () => Circles(4.1, LidHoles), cut:true);
                Extrude("PCB_standoff_floor_mounts", FloorBottom-1, Floor+1, () => Circles(3.4, BoardHoles), cut:true, define:true);
                Extrude("Raised_power_tray_seats", Floor, TrayBottom, () => Circles(7, Tray1Holes.Concat(Tray2Holes).ToArray()));
                Extrude("Power_tray_M3_through_mounts", FloorBottom-1, TrayBottom+.5,
                        () => Circles(3.4, Tray1Holes.Concat(Tray2Holes).ToArray()), cut:true);
                Extrude("Underside_feet", FloorBottom-5, FloorBottom, () => Circles(11, FootPoints));
                foreach (Port p in Ports)
                {
                    double[] b = WallWindow(p);
                    Extrude(p.Name + "_cable_opening", p.Low, p.High, () => Rect(b[0],b[1],b[2],b[3]), cut:true);
                }
                Extrude("Low_air_inlets", 2, 6, () => {
                    foreach (double center in new[] {-78.0,-53.0,-28.0,84.0,103.0})
                        Rect(center-7,center+7,South-Wall-1,South+1);
                    foreach (double center in new[] {-76.0,-46.0,78.0,98.0})
                        Rect(center-7,center+7,North-1,North+Wall+1);
                }, cut:true);
                // Positive frame lands stay below the nominal wire-channel Z range.
                Extrude("Strain_relief_anchor_necks", Floor, -3.6,
                         () => Circles(5, Anchors));
                Extrude("Strain_relief_fastener_pilots", Floor-2, -2.6,
                         () => Circles(2.7, Anchors), cut:true);
            });
            PartFile(Lid, LidColor, () => {
                Extrude("Lid_plate", Rim, Rim+LidThickness, OuterProfile, define:true);
                Extrude("Lid_M3_clearance", Rim-1, Rim+LidThickness+1, () => Circles(3.4, LidHoles), cut:true);
                Extrude("Dual_DRV8874_exhaust", Rim-1, Rim+LidThickness+1, () => {
                    foreach (double x in new[] {43.0,63.5})
                        foreach (double y in new[] {20.9,25.3,29.7,34.1}) Rect(x-8,x+8,y-1.25,y+1.25);
                }, cut:true);
                Extrude("MOD1_exhaust", Rim-1, Rim+LidThickness+1, () => {
                    foreach (double y in new[] {-9.0,-2.0,5.0,12.0,19.0,26.0}) Rect(-76,-42,y-1.25,y+1.25);
                }, cut:true);
                Extrude("MOD2_exhaust", Rim-1, Rim+LidThickness+1, () => {
                    foreach (double y in new[] {83.0,89.0,95.0,101.0}) Rect(-72,-48,y-1.25,y+1.25);
                }, cut:true);
            });
        }

        private void Tray(string name, double[] b, double[][] mounting, double[] strapX, double[] strapY, bool lidPostReliefs = false)
        {
            PartFile(name, MountColor, () => {
                Extrude("Replaceable_module_plate", TrayBottom, TrayTop, () => Rect(b[0],b[1],b[2],b[3]));
                if (lidPostReliefs)
                    Extrude("Clear_lid_mount_posts", TrayBottom-.5, TrayTop+.5, () => {
                        Rect(-104,-98,-18,-14);
                        Rect(-15,-13,34,38);
                    }, cut:true);
                Extrude("M3_base_pattern", TrayBottom-.5, TrayTop+.5, () => Circles(3.4, mounting), cut:true);
                Extrude("Adjustable_strap_slots", TrayBottom-.5, TrayTop+.5, () => {
                    foreach (double x in strapX)
                        foreach (double y in strapY) Rect(x-7,x+7,y-1.5,y+1.5);
                }, cut:true);
            });
        }

        private void BuildElectronics()
        {
            Tray(Tray1, new[] {-103.0,-14,-17,37}, Tray1Holes, new[] {-80.0,-38}, new[] {-14.5,33.5}, lidPostReliefs:true);
            Tray(Tray2, new[] {-98.0,-20,76,109}, Tray2Holes, new[] {-76.0,-47}, new[] {78.5,106.5});
            Shape(Mod1, Metal, new[] {-97.0,-21,-12,31,TrayTop,TrayTop+32});
            Shape(Mod2, Black, new[] {-88.0,-32,81,103,TrayTop,TrayTop+19});
            PartFile(Board, Green, () => {
                Extrude("Board_100x92x1p6", BoardBottom, 0, () => Rect(0,100,0,92), define:true);
                Extrude("Four_D3p2_NPTH_92x84", BoardBottom-.2, .2, () => Circles(3.2, BoardHoles), cut:true, define:true);
            });
            PartFile(Spacer, Metal, () => {
                Extrude("D6_body_H6", 0, BoardBottom-Floor, () => Circles(6, Points(0,0)));
                Extrude("M3_bore_envelope", -.2, BoardBottom-Floor+.2, () => Circles(3.2, Points(0,0)), cut:true);
            });
            Shape(Mini, new[] {.12,.38,.62}, new[] {9.6,62.6,46,67,0,16});
            Shape(Driver, new[] {.67,.24,.20}, new[] {-7.62,7.62,-8.89,8.89,0,12});
            Shape(Sink, Metal, new[] {-7.0,7,-7,7,0,6});
            PartFile(Cap, Black, () => Extrude("D10_x_H21", 0, 21, () => Circles(10, Points(0,0))));
            foreach (Port p in Ports.Where(p => p.Height > 0))
            {
                double x = (p.Side == "right" ? p.Depth : p.Width) / 2;
                double y = (p.Side == "right" ? p.Width : p.Depth) / 2;
                Shape(p.Name + "_Envelope", p.Height > 5 ? Green : Metal, new[] {-x,x,-y,y,0,p.Height});
            }
        }

        private void Place(string key, string name = null, double x = 0, double y = 0, double z = 0)
        {
            placements.Add(new Placement(key, name ?? key, x, y, z));
        }

        private void DefineAssembly()
        {
            Place(Base);
            Place(Lid);
            Place(Tray1);
            Place(Tray2);
            Place(Mod1);
            Place(Mod2);
            Place(Board);
            for (int i = 0; i < BoardHoles.Length; i++)
                Place(Spacer, "M3_standoff_" + (i+1), BoardHoles[i][0], BoardHoles[i][1], Floor);
            Place(Mini);
            Place(Driver, "MOD3A_DRV8874", 43, 27.5);
            Place(Driver, "MOD3B_DRV8874", 63.5, 27.5);
            Place(Sink, "MOD3A_heatsink", 43, 27.5, 12);
            Place(Sink, "MOD3B_heatsink", 63.5, 27.5, 12);
            Place(Cap, null, 79.7, 26);
            foreach (Port p in Ports.Where(p => p.Height > 0))
                Place(p.Name + "_Envelope", null, p.X, p.Y);
        }

        private ModelDoc2 Open(string path, int type)
        {
            if (sw.GetOpenDocumentByName(path) != null)
                throw new InvalidOperationException("Close the already-open delivery document before rerunning: " + path);
            int error = 0, warning = 0;
            var result = sw.OpenDoc6(path, type, 3, "", ref error, ref warning) as ModelDoc2;
            if (result == null || error != 0) throw new InvalidOperationException("Open " + path + " " + error + "/" + warning);
            return result;
        }

        private void Assemble()
        {
            var math = (MathUtility)sw.GetMathUtility();
            ModelDoc2 assembly = null;
            try
            {
                foreach (string key in placements.Select(p => p.Key).Distinct())
                {
                    var part = Open(Part(key), 1);
                    ownedParts.Add(part.GetTitle());
                }
                assembly = New("gb_assembly.asmdot");
                var adding = (AssemblyDoc)assembly;
                foreach (Placement p in placements)
                {
                    var c = adding.AddComponent5(Part(p.Key), 0, "", false, "", 0, 0, 0);
                    if (c == null) throw new InvalidOperationException("Insert " + p.Name);
                    if (p.Name != p.Key) c.Name2 = p.Name + "-1";
                    c.Transform2 = (MathTransform)math.CreateTransform(new[] {
                        1d,0,0,0,1,0,0,0,1,M(p.X),M(p.Y),M(p.Z),1,0,0,0 });
                    if (!c.IsFixed())
                    {
                        if (!c.Select4(false, null, false)) throw new InvalidOperationException("Select " + p.Name);
                        adding.FixComponent();
                    }
                    if (!c.IsFixed()) throw new InvalidOperationException("Fix " + p.Name);
                    assembly.ClearSelection2(true);
                }
                Save(assembly, AssemblyPath);
            }
            finally
            {
                if (assembly != null) sw.CloseDoc(assembly.GetTitle());
                foreach (string title in ownedParts) sw.CloseDoc(title);
                ownedParts.Clear();
            }
        }

        public void Build()
        {
            if (Directory.Exists(root)) throw new IOException("Use a new directory: " + root);
            Directory.CreateDirectory(parts);
            BuildShell();
            BuildElectronics();
            DefineAssembly();
            Assemble();
        }

        [STAThread]
        public static int Main(string[] args)
        {
            try
            {
                if (args.Length == 0 || args.Length > 2 || (args.Length == 2 && args[1] != "--verify"))
                    throw new ArgumentException("Usage: BuildRevCControlBox <output-directory> [--verify]");
                SldWorks application;
                try { application = (SldWorks)Marshal.GetActiveObject("SldWorks.Application.34"); }
                catch (COMException) { application = (SldWorks)Activator.CreateInstance(Type.GetTypeFromProgID("SldWorks.Application.34")); }
                var generator = new BuildRevCControlBox(application, Path.GetFullPath(args[0]));
                if (args.Length == 1) generator.Build();
                generator.Verify();
                return 0;
            }
            catch (Exception ex) { Console.Error.WriteLine(ex); return 1; }
        }

        private static double Volume(Body2 body)
        {
            var properties = body.GetMassProperties(1) as double[];
            if (properties == null || properties.Length < 4) throw new InvalidOperationException("Missing solid volume");
            return properties[3] * 1e9;
        }

        private static void Near(double actual, double expected, string label, double tolerance = .025)
        {
            if (Math.Abs(actual - expected) > tolerance)
                throw new InvalidOperationException(label + " measured " + actual + ", expected " + expected);
        }

        private static double[] Bounds(Body2 body)
        {
            var b = new double[6];
            for (int i = 0; i < 6; i++)
            {
                var direction = new double[3];
                direction[i%3] = i < 3 ? -1 : 1;
                double x, y, z;
                if (!body.GetExtremePoint(direction[0], direction[1], direction[2], out x, out y, out z))
                    throw new InvalidOperationException("Solid extreme point");
                b[i] = new[] {x,y,z}[i%3] * 1000;
            }
            return b;
        }

        private static void MatchBounds(double[] b, string expected, params double[] reference)
        {
            for (int i = 0; i < reference.Length; i++) Near(b[i], reference[i], expected + " axis bound " + i);
        }

        private void CheckFeature(Feature feat)
        {
            bool warning;
            int code = feat.GetErrorCode2(out warning);
            if (code != 0 && !warning) throw new InvalidOperationException("Feature " + feat.Name + " error " + code);
            if (feat.GetTypeName2() != "ProfileFeature") return;
            var sketch = (Sketch)feat.GetSpecificFeature2();
            var relations = ((object[])sketch.RelationManager.GetRelations(0) ?? new object[0]).Cast<SketchRelation>().ToArray();
            var children = ((object[])feat.GetChildren() ?? new object[0]).Cast<Feature>().Select(f => f.Name).ToArray();
            var owner = (Feature)feat.GetOwnerFeature();
            if (owner == null && children.Length == 0) throw new InvalidOperationException("Unused sketch " + feat.Name);
            sketchEvidence[feat.Name] = new {
                constraint_status = sketch.GetConstrainedStatus(),
                dimensions = relations.Count(r => r.GetDisplayDimension() != null),
                fix_relations = relations.Count(r => new[] {17,70,74}.Contains(r.GetRelationType())),
                consumer = owner == null ? children : new[] {owner.Name}, feature_code = code
            };
        }

        private object CheckPart(ModelDoc2 doc)
        {
            if (!doc.ForceRebuild3(false)) throw new InvalidOperationException("Reopen part rebuild " + doc.GetTitle());
            for (var feature = (Feature)doc.FirstFeature(); feature != null; feature = (Feature)feature.GetNextFeature())
            {
                CheckFeature(feature);
                for (var child = (Feature)feature.GetFirstSubFeature(); child != null; child = (Feature)child.GetNextSubFeature())
                    CheckFeature(child);
            }
            var snapshots = new Dictionary<string, object>(sketchEvidence);
            sketchEvidence.Clear();
            return snapshots;
        }

        private static double[][] CheckBoardHoles(Body2 board)
        {
            var holes = new List<double[]>();
            foreach (Face2 face in (object[])board.GetFaces())
            {
                var surface = (Surface)face.GetSurface();
                if (!surface.IsCylinder()) continue;
                var axis = (double[])surface.CylinderParams;
                Near(Math.Abs(axis[5]), 1, "PCB hole axis");
                Near(axis[6] * 2000, 3.2, "PCB hole diameter");
                holes.Add(new[] {axis[0]*1000, axis[1]*1000, axis[6]*2000});
            }
            if (holes.Count != 4) throw new InvalidOperationException("PCB hole face count: " + holes.Count);
            foreach (double[] point in BoardHoles)
                if (!holes.Any(h => Math.Abs(h[0]-point[0]) < .025 && Math.Abs(h[1]-point[1]) < .025))
                    throw new InvalidOperationException("PCB hole location missing " + string.Join(",", point));
            return holes.ToArray();
        }

        private Body2 BoxProbe(double[] limits)
        {
            var m = (Modeler)sw.GetModeler();
            var body = m.CreateBodyFromBox3(new[] {
                M((limits[0]+limits[1])/2), M((limits[2]+limits[3])/2), M(limits[4]), 0,0,1,
                M(limits[1]-limits[0]), M(limits[3]-limits[2]), M(limits[5]-limits[4])
            });
            if (body == null) throw new InvalidOperationException("Create clearance probe");
            return body;
        }

        private object Clearance(string name, double[] limits, IDictionary<string,Body2> solids, bool solidExpected = false)
        {
            Body2 probe = BoxProbe(limits);
            var hits = new Dictionary<string,double>();
            int broadPhaseTests = 0;
            foreach (var item in solids)
            {
                double[] b = Bounds(item.Value);
                if (Enumerable.Range(0,3).Any(i => b[i+3] <= limits[2*i]+.001 || b[i] >= limits[2*i+1]-.001))
                    continue;
                broadPhaseTests++;
                var body = (Body2)item.Value.Copy();
                int code;
                var raw = body.Operations2((int)swBodyOperationType_e.SWBODYINTERSECT, (Body2)probe.Copy(), out code) as object[];
                if (!new[] {0,5,6,1067}.Contains(code))
                    throw new InvalidOperationException(name + " kernel code " + code + " vs " + item.Key);
                double volume = raw == null ? 0 : raw.Cast<Body2>().Sum(hit => Volume(hit));
                if (volume > .001) hits.Add(item.Key, volume);
            }
            if ((hits.Count != 0) != solidExpected)
                throw new InvalidOperationException(name + " failed solid check: " + string.Join(", ", hits.Keys));
            return new { name, limits_mm = limits, kernel_pairs = broadPhaseTests, hits_mm3 = hits, expected_solid = solidExpected };
        }

        private static double[] CableProbe(Port p)
        {
            if (p.Side == "left") return new[] {UsbWall-Wall-2, p.X-.02, UsbY-8, UsbY+8, 4, 20};
            double halfWidth = (p.Opening-2) / 2;
            double z = p.Height > 5 ? 12 : 9;
            if (p.Side == "right") return new[] {p.X+p.Depth/2+.02,East+Wall+2,p.Y-halfWidth,p.Y+halfWidth, .2,z};
            if (p.Side == "top") return new[] {p.X-halfWidth,p.X+halfWidth,p.Y+p.Depth/2+.02,North+Wall+2,.2,z};
            return new[] {p.X-halfWidth,p.X+halfWidth,South-Wall-2,p.Y-p.Depth/2-.02,.2,z};
        }

        private void View(ModelDoc2 doc, string name, swStandardViews_e view)
        {
            doc.ShowNamedView2("", (int)view);
            doc.ViewZoomtofit2();
            doc.GraphicsRedraw2();
            if (!doc.SaveBMP(Path.Combine(review, name+".bmp"), 1500, 950))
                throw new InvalidOperationException("View export " + name);
        }

        private void Verify()
        {
            if (placements.Count == 0) DefineAssembly();
            Directory.CreateDirectory(review);
            var doc = Open(AssemblyPath, 2);
            try
            {
                var asm = (AssemblyDoc)doc;
                int resolved = asm.ResolveAllLightWeightComponents(false);
                if (!doc.ForceRebuild3(false)) throw new InvalidOperationException("Initial assembly rebuild");
                var components = ((object[])asm.GetComponents(true)).Cast<Component2>().ToArray();
                if (components.Length != placements.Count)
                    throw new InvalidOperationException("Unexpected component count " + components.Length);
                var solids = new Dictionary<string,Body2>();
                var models = new Dictionary<string,object>();
                var componentNames = new Dictionary<string,string>();
                Component2 lidComponent = null;
                foreach (Component2 c in components)
                {
                    string path = c.GetPathName(), stem = Path.GetFileNameWithoutExtension(path);
                    if (!String.Equals(path, Part(stem), StringComparison.OrdinalIgnoreCase) || !File.Exists(path))
                        throw new InvalidOperationException("Unresolved or external reference " + path);
                    var part = (ModelDoc2)c.GetModelDoc2();
                    if (part == null || !c.IsFixed())
                        throw new InvalidOperationException("Component " + c.Name2 + " has document=" + (part != null) +
                            ", fixed=" + c.IsFixed() + ", suppression=" + c.GetSuppression2() + ", resolve=" + resolved);
                    if (!models.ContainsKey(stem)) models.Add(stem, CheckPart(part));
                    var bodies = (object[])((PartDoc)part).GetBodies2(0, false);
                    if (bodies == null || bodies.Length != 1) throw new InvalidOperationException("Part body count " + path);
                    var transform = c.Transform2;
                    var values = (double[])transform.ArrayData;
                    for (int i = 0; i < 9; i++) Near(values[i], i % 4 == 0 ? 1 : 0, c.Name2+" rotation", 1e-7);
                    Near(values[12], 1, c.Name2+" scale", 1e-7);
                    Placement target = placements.SingleOrDefault(p => p.Key == stem &&
                            Math.Abs(values[9]*1000-p.X) < .02 && Math.Abs(values[10]*1000-p.Y) < .02 &&
                            Math.Abs(values[11]*1000-p.Z) < .02);
                    if (target == null) throw new InvalidOperationException("Misplaced " + c.Name2 + " " + string.Join(",",values));
                    Body2 body = (Body2)((Body2)bodies[0]).Copy();
                    if (!body.ApplyTransform(transform)) throw new InvalidOperationException("Transform body " + c.Name2);
                    solids.Add(target.Name, body);
                    componentNames.Add(target.Name, c.Name2);
                    if (stem == Lid) lidComponent = c;
                }
                if (!doc.ForceRebuild3(false) || lidComponent == null) throw new InvalidOperationException("Assembly rebuild");

                var im = asm.InterferenceDetectionManager;
                im.TreatCoincidenceAsInterference = false;
                im.IgnoreHiddenBodies = false;
                im.ShowIgnoredInterferences = true;
                im.IncludeMultibodyPartInterferences = true;
                im.UseTransform = true;
                var interferences = new List<object>();
                try
                {
                    foreach (Interference hit in (object[])im.GetInterferences() ?? new object[0])
                        interferences.Add(new { volume_mm3 = hit.Volume * 1e9, components = ((object[])hit.Components).Cast<Component2>().Select(c => c.Name2).ToArray() });
                }
                finally { im.Done(); }
                if (interferences.Count > 0)
                    throw new InvalidOperationException("Interferences " + new JavaScriptSerializer().Serialize(interferences));

                var bounds = solids.ToDictionary(p => p.Key, p => Bounds(p.Value));
                var pcb = solids[Board];
                var pcbBounds = Bounds(pcb);
                var lidBounds = Bounds(solids[Lid]);
                MatchBounds(pcbBounds, Board, 0,0,BoardBottom,100,92,0);
                MatchBounds(Bounds(solids[Base]), Base, -108,-24,-16.6,125,116,Rim);
                MatchBounds(lidBounds, Lid, -108,-24,Rim,125,116,Rim+LidThickness);
                var holes = CheckBoardHoles(pcb);
                Near(Volume(pcb), (100*92 - 4*Math.PI*1.6*1.6)*1.6, "PCB volume", .1);
                foreach (var item in bounds.Where(p => p.Key.StartsWith("M3_standoff_")))
                {
                    Near(item.Value[2], Floor, item.Key+" floor");
                    Near(item.Value[5], BoardBottom, item.Key+" PCB underside");
                    Near(item.Value[3]-item.Value[0], 6, item.Key+" diameter");
                }
                var driverA = bounds.Single(p => p.Key.StartsWith("MOD3A_DRV8874")).Value;
                var driverB = bounds.Single(p => p.Key.StartsWith("MOD3B_DRV8874")).Value;
                var cap = bounds.Single(p => p.Key.StartsWith(Cap)).Value;
                var mini = bounds.Single(p => p.Key.StartsWith(Mini)).Value;
                MatchBounds(driverA, "DRV8874 M1", 35.38,18.61,0,50.62,36.39,12);
                MatchBounds(driverB, "DRV8874 M2", 55.88,18.61,0,71.12,36.39,12);
                MatchBounds(cap, Cap, 74.7,21,0,84.7,31,21);
                MatchBounds(mini, Mini, 9.6,46,0,62.6,67,16);

                var enclosure = solids.Where(p => p.Key == Base || p.Key == Lid)
                                      .ToDictionary(p => p.Key, p => p.Value);
                var probes = new List<object> {
                    Clearance("floor witness", new[] {8d,12,8,12,FloorBottom+.2,Floor-.2}, enclosure, true),
                    Clearance("solder-tail space excluding coaxial standoffs", new[] {.02,99.98,.02,91.98,Floor+.02,BoardBottom-.02},
                              solids.Where(p => !p.Key.StartsWith("M3_standoff_")).ToDictionary(p => p.Key,p => p.Value)),
                    Clearance("ST-LINK straight plug and extraction", new[] {62.62,86.62,51,61,4,17}, solids),
                };
                probes.AddRange(Ports.Select(p => Clearance(p.Name + " straight cable corridor", CableProbe(p), solids)));
                foreach (double x in new[] {43.0,63.5})
                {
                    probes.Add(Clearance("heatsink plume x=" + x, new[] {x-7,x+7,20.5,34.5,18.02,Rim-.02}, solids));
                    foreach (double y in new[] {20.9,25.3,29.7,34.1})
                        probes.Add(Clearance("through exhaust " + x + "," + y, new[] {x-7.9,x+7.9,y-1.15,y+1.15,Rim-.2,Rim+LidThickness+.2}, enclosure));
                }
                // A slip gauge through each PCB mounting stack checks PCB / spacer / floor hole alignment.
                foreach (double[] p in BoardHoles)
                    probes.Add(Clearance("coaxial M3 stack " + string.Join(",", p),
                        new[] {p[0]-1,p[0]+1,p[1]-1,p[1]+1,FloorBottom-.2,.2}, solids));

                var data = new {
                    solidworks_revision = sw.RevisionNumber(), rebuild_passed = true, component_count = components.Length,
                    references = models.Keys.Select(k => "parts/" + k + ".SLDPRT").OrderBy(s => s).ToArray(),
                    sketch_readback = models, component_tree_names = componentNames, body_bounds_xyzxyz_mm = bounds,
                    pcb_holes_x_y_d_mm = holes, native_interferences = interferences, probes,
                    measured_clearances_mm = new {
                        pcb_underside_to_floor = pcbBounds[2]-Floor, pcb_top_to_lid = lidBounds[2]-pcbBounds[5],
                        C1_to_lid = lidBounds[2]-cap[5], DRV8874_gap = driverB[0]-driverA[3],
                        sinks_to_lid = lidBounds[2]-bounds.Where(p => p.Key.Contains("_heatsink")).Max(p => p.Value[5]),
                        C1_to_J4 = bounds.Single(p => p.Key.StartsWith("J4_MOTOR_IN")).Value[0]-cap[3],
                        board_edge_to_right_wall = East-pcbBounds[3], board_edge_to_bottom_wall = pcbBounds[1]-South,
                        board_edge_to_top_wall = North-pcbBounds[4], USB_plug_face_to_inner_wall = mini[0]-UsbWall
                    }
                };
                string report = Path.Combine(root, "native_verification.json");
                File.WriteAllText(report, new JavaScriptSerializer { MaxJsonLength=10000000 }.Serialize(data));
                View(doc, "closed_isometric", swStandardViews_e.swIsometricView);
                lidComponent.Visible = 0;
                View(doc, "open_isometric", swStandardViews_e.swIsometricView);
                View(doc, "open_board_plan", swStandardViews_e.swFrontView);
                View(doc, "open_right_side", swStandardViews_e.swRightView);
                lidComponent.Visible = 1;
                Console.WriteLine("VERIFIED " + components.Length + " components, " + probes.Count + " gauges, 0 interferences");
            }
            finally { sw.CloseDoc(doc.GetTitle()); }
        }
    }
}
