using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;
using SolidWorks.Interop.sldworks;

namespace VPipeRobotSolidWorks
{
    internal sealed partial class Generator
    {
        private readonly Dictionary<string, string> trialParts = new Dictionary<string, string> {
            {"M5_Front_Drive_Stop_Seat", "P01_Front_Drive_Arm"},
            {"M5_Front_Opposite_Stop_Seat", "P02_Front_Opposite_Arm"},
            {"V5_Rear_Drive_Rail_Metal", "P03_Rear_Drive_Arm"},
            {"V5_Rear_Opposite_Rail_Metal", "P04_Rear_Opposite_Arm"},
            {"V3_DrivenWheel_D60_W28_D18D", "P05_Drive_Wheel"},
            {"V3_PassiveWheel_D60_W28_D24D", "P06_Centre_Wheel"},
            {"V3_SpringGuide_OD21p8", "P07_Centre_Spacer"},
            {"M5_Lock_Strut_Plate", "P10_Lock_Strut"},
            {"M5_Lock_Fixed_Pin", "P11_Fixed_Lock_Pin"},
            {"M5_Lock_Slider_Pin", "P12_Sliding_Lock_Pin"},
            {"M5_Lock_Spacer", "P13_Lock_Spacer"},
            {"M5_Lock_M4x20_ISO4762_Core", "REF_M4x20_Adjuster"},
            {"V3_DriveShaft_D8_Flat_L74", "REF_D8x74_Rod"},
            {"V4_CenterAxle_D8_L98p25_LocatingPocket", "REF_D8x98p25_Rod"},
            {"M5_Stop_Shoulder_Pin_D4", "REF_D4x10_Stop_Dowel"},
            {"V5_Rail_Cover_Print", "A01_Rail_Cover"},
            {"V4_Sensor_Front_Clip_RaisedSeat", "A02_Sensor_Front_Clip"},
            {"JointSensor_Rear_MagnetClip_Clamped_PA12", "A03_Sensor_Rear_Clip"}
        };

        private Body2 TrialCylinderY(double x, double first, double last, double diameter)
        {
            return CylinderBody(new V3(x, (first + last) / 2, 0), Ey, diameter, last - first);
        }

        private Body2 TrialCylinderZ(double x, double first, double last, double diameter)
        {
            return CylinderBody(new V3(x, 0, (first + last) / 2), Ez, diameter, last - first);
        }

        private Body2 TrialSource(string stem)
        {
            return ReadV4Body(stem + ".SLDPRT");
        }

        private void BuildTrialArms()
        {
            foreach (string source in trialParts.Keys.Where(key => key.Contains("Stop_Seat") || key.EndsWith("Rail_Metal")))
            {
                string name = trialParts[source];
                bool driven = source.Contains("_Drive_");
                bool front = source.Contains("_Front_");
                Body2 rail = TrialSource(source);
                // Six-millimeter-long printed journal at the verified bearing station.
                double start = driven ? 26.5 : 20;
                rail = Join(rail, TrialCylinderY(0, start, start + 6, 19.35), "trial wheel journal blank");
                rail = Cut(rail, TrialCylinderY(0, start - 1, start + 7, 8.40), "trial wheel rod running bore");
                rail = Cut(rail, TrialCylinderY(165, 38, 52, 8.40), "trial axle rod running bore");
                rail = Cut(rail, TrialCylinderY(125, 28, 43, 10.55), "trial lock pin clearance");
                if (front)
                    rail = Cut(rail, TrialCylinderY(155.5, 39.7, 51.2, 4.40), "smooth dowel through the two stop supports");
                SaveBodyPart(name, rail, Aluminum);
                Body2 hinge = Cut((Body2)rail.Copy(), Box(-70, 112, -4, 58, -30, 80), "hinge-only trial coupon cut");
                SaveBodyPart("H" + name.Substring(1) + "_Hinge_Coupon", hinge, Aluminum);
            }
        }

        private void BuildTrialWheels()
        {
            const string drive = "V3_DrivenWheel_D60_W28_D18D";
            const string center = "V3_PassiveWheel_D60_W28_D24D";
            Body2 wheel = Join(TrialSource(drive), TrialCylinderZ(0, -14, 14, 19), "drive wheel fills nominal D bore");
            wheel = Join(wheel, TrialCylinderZ(0, -16, 16, 18), "integrated drive hub");
            SaveBodyPart(trialParts[drive], Cut(wheel, TrialCylinderZ(0, -18, 18, 8.40), "smooth steel rod bore"), Black);
            wheel = Join(TrialSource(center), TrialCylinderZ(0, -14, 14, 24.6), "center wheel integrated hub");
            SaveBodyPart(trialParts[center], Cut(wheel, TrialCylinderZ(0, -16, 16, 8.40), "smooth center rod bore"), Black);
            SaveBodyPart("P07_Centre_Spacer", Ring(new V3(), Ez, 21.8, 8.40, 25), Blue);
            SaveBodyPart("H05_Centre_Width_Sleeve", Ring(new V3(), Ez, 21.8, 8.40, 28), Blue);
            SaveBodyPart("P09_Gear_Side_Spacer", Ring(new V3(), Ez, 15, 8.40, 10.1), Blue);
            SaveBodyPart("P09_Opposite_Spacer", Ring(new V3(), Ez, 15, 8.40, 3.6), Blue);
            foreach (double thickness in new[] {.6, .9, 1.2})
                SaveBodyPart("P08_Axle_Shim_" + ((int)Math.Round(thickness * 10)), Ring(new V3(), Ez, 14, 8.40, thickness), Blue);

            SaveBodyPart("G01_Motor_Gear_45T", Cut(TrialSource("Gear45_Motor_D6D_Centered"),
                TrialCylinderZ(0, -5, 5, 6.35), "6 mm steel rod bore"), Black);
            SaveBodyPart("G02_Wheel_Gear_45T", Cut(TrialSource("Gear45_Wheel_D8D_Centered"),
                TrialCylinderZ(0, -5, 5, 8.35), "8 mm steel rod bore"), Black);
            Body2 bench = Box(-9, 54, -9, 9, 0, 8);
            bench = Cut(bench, TrialCylinderZ(0, -1, 9, 6.35), "gear bench motor pin bore");
            bench = Cut(bench, TrialCylinderZ(45, -1, 9, 8.35), "gear bench wheel pin bore");
            SaveBodyPart("G03_45mm_Gear_Bench", bench, Aluminum);
        }

        private void BuildTrialLock()
        {
            Body2 strut = TrialSource("M5_Lock_Strut_Plate");
            strut = Cut(strut, TrialCylinderY(0, -56, -50.6, 10.55), "fixed socket pin clearance");
            double far = 80 * Math.Sin(65 * Math.PI / 180);
            Body2 slot = Box(64, far, -57.8, -50.8, -5.275, 5.275);
            slot = Join(slot, TrialCylinderY(64, -57.8, -50.8, 10.55), "release slot near end");
            slot = Join(slot, TrialCylinderY(far, -57.8, -50.8, 10.55), "release slot far end");
            SaveBodyPart("P10_Lock_Strut", Cut(strut, slot, "print fit relief for slider travel"), Aluminum);
            foreach (string key in new[] {"M5_Lock_Fixed_Pin", "M5_Lock_Slider_Pin"})
                SaveBodyPart(trialParts[key], TrialSource(key), Black);
            SaveBodyPart("P13_Lock_Spacer", Ring(new V3(0, -44.9, 0), Ey, 16, 10.55, 12.8), Blue);
            SaveBodyPart("REF_D8x74_Rod", TrialCylinderZ(0, -37, 37, 8), Aluminum);
            SaveBodyPart("REF_D8x98p25_Rod", TrialCylinderZ(0, -46.25, 52, 8), Aluminum);
            SaveBodyPart("REF_D4x10_Stop_Dowel", TrialCylinderY(155.5, 40.35, 50.35, 4), Aluminum);
            SaveBodyPart("REF_M4x20_Adjuster", TrialSource("M5_Lock_M4x20_ISO4762_Core"), Black);
        }

        private void BuildTrialGauges()
        {
            Body2 coupon = Box(-36, 36, -15, 15, 0, 6);
            for (int index = 0; index < 4; index++)
            {
                double x = -24 + 16 * index;
                coupon = Cut(coupon, CylinderBody(new V3(x, -7, 3), Ez, 4.10 + .10 * index, 8), "stop dowel coupon");
                coupon = Cut(coupon, CylinderBody(new V3(x, 6, 3), Ez, 10.15 + .15 * index, 8), "lock pin coupon");
            }
            SaveBodyPart("C02_4mm_10mm_Hole_Coupon", coupon, Blue);
            foreach (int id in new[] {140,150,160})
                SaveBodyPart("R" + id + "_Pipe_Throat_Gauge", Ring(new V3(), Ez, id + 12, id, 8), Gold);
            foreach (var pair in new Dictionary<string, string> {
                {"V5_Fit_Coupon_8mm_19mm", "C01_8mm_19mm_Hole_Coupon"},
                {"V5_Rail_Cover_Print", "A01_Rail_Cover"},
                {"V4_Sensor_Front_Clip_RaisedSeat", "A02_Sensor_Front_Clip"},
                {"JointSensor_Rear_MagnetClip_Clamped_PA12", "A03_Sensor_Rear_Clip"},
                {"V3_Strainsleeve", "A04_Cable_Sleeve"},
                {"M5_External_Cable_Saddle_Test_Envelope", "A05_Cable_Saddle"},
                {"M5_SPI_Soft_Line_Clip_Test_Envelope", "A06_SPI_Clip"}
            })
                SaveBodyPart(pair.Value, TrialSource(pair.Key), Blue);
        }

        public void BuildFirstPrintTrial()
        {
            BuildTrialArms();
            BuildTrialWheels();
            BuildTrialLock();
            BuildTrialGauges();
        }

        private string TrialKey(string source, bool hingeOnly)
        {
            string key = trialParts.ContainsKey(source) ? trialParts[source] : source;
            if (hingeOnly && key.StartsWith("P0") && key.EndsWith("_Arm"))
                return "H" + key.Substring(1) + "_Hinge_Coupon";
            return hingeOnly && key == "P06_Centre_Wheel" ? "H05_Centre_Width_Sleeve" : key;
        }

        public void AssembleFirstPrintTrial(string audit, bool hingeOnly)
        {
            var data = new JavaScriptSerializer { MaxJsonLength = 10000000 }
                .Deserialize<Dictionary<string, object>>(File.ReadAllText(audit));
            var placements = ((IEnumerable)data["components"]).Cast<Dictionary<string, object>>()
                .Where(row => trialParts.ContainsKey(Path.GetFileNameWithoutExtension((string)row["file"])) ||
                              ((string)row["file"]).StartsWith("TestPipe_ID")).ToArray();
            if (hingeOnly)
                placements = placements.Where(row => {
                    string key = TrialKey(Path.GetFileNameWithoutExtension((string)row["file"]), true);
                    return !key.StartsWith("TestPipe") && !key.StartsWith("A0") &&
                           key != "P05_Drive_Wheel" && key != "REF_D8x74_Rod";
                }).ToArray();
            var paths = new List<string>();
            ModelDoc2 model = null;
            try
            {
                var sources = placements.Select(row => Path.GetFileNameWithoutExtension((string)row["file"]))
                    .Concat(new[] {"P09_Gear_Side_Spacer", "P09_Opposite_Spacer", "P08_Axle_Shim_9"});
                foreach (string source in sources.Distinct())
                {
                    string key = TrialKey(source, hingeOnly);
                    Register(key);
                    int e = 0, w = 0;
                    string path = PartPath(key);
                    if (_sw.OpenDoc6(path, 1, 3, "", ref e, ref w) == null || e != 0)
                        throw new InvalidOperationException("Trial part read " + path);
                    paths.Add(path);
                }
                model = (ModelDoc2)_sw.NewDocument(_asmTemplate, 0, 0, 0);
                if (model == null) throw new InvalidOperationException("New trial assembly");
                foreach (var row in placements)
                {
                    string source = Path.GetFileNameWithoutExtension((string)row["file"]);
                    string key = TrialKey(source, hingeOnly);
                    var t = ((IEnumerable)row["transform"]).Cast<object>().Select(value => Convert.ToDouble(value)).ToArray();
                    V3 x = new V3(t[0], t[1], t[2]);
                    V3 y = new V3(t[3], t[4], t[5]);
                    V3 z = new V3(t[6], t[7], t[8]);
                    var assembly = (AssemblyDoc)model;
                    V3 centre = new V3(t[9], t[10], t[11]) * 1000;
                    Add(assembly, key, (string)row["name"], centre, x, y, z);
                    if (key == "REF_D8x74_Rod")
                    {
                        Add(assembly, "P09_Gear_Side_Spacer", "GEAR_SIDE_SPACER", centre + z * 21.05, x, y, z);
                        Add(assembly, "P09_Opposite_Spacer", "OPPOSITE_SPACER", centre - z * 17.8, x, y, z);
                    }
                    else if (key == "REF_D8x98p25_Rod")
                        foreach (double end in new[] {-39.95, 39.95})
                            Add(assembly, "P08_Axle_Shim_9", "CENTRE_AXLE_SHIM", centre + z * end, x, y, z);
                }
                model.ClearSelection2(true);
                string name = Path.GetFileName(audit).Replace("_audit.json", "").Replace("V5_Robot_", "");
                if (hingeOnly) name = "Bench_Hinge";
                if (!model.ForceRebuild3(false) || model.SaveAs3(Path.Combine(_root, "Print_Trial_" + name + ".SLDASM"), 0, 1) != 0)
                    throw new InvalidOperationException("Could not save trial pose " + name);
                Console.WriteLine("TRIAL_POSE " + name);
            }
            finally
            {
                if (model != null) _sw.CloseDoc(model.GetTitle());
                foreach (string path in paths)
                {
                    var open = _sw.GetOpenDocumentByName(path) as ModelDoc2;
                    if (open != null) _sw.CloseDoc(open.GetTitle());
                }
            }
        }
    }

    internal static class BuildFirstPrintTrial
    {
        [STAThread]
        public static int Main(string[] args)
        {
            try
            {
                if (args.Length < 1 || args.Length > 3 || (args.Length == 3 && args[2] != "--hinge-only"))
                    throw new ArgumentException("Usage: BuildFirstPrintTrial <stage> [native pose audit JSON [--hinge-only]]");
                var sw = (SldWorks)Activator.CreateInstance(Type.GetTypeFromProgID("SldWorks.Application.34"));
                var generator = new Generator(sw, Path.GetFullPath(args[0]), 150);
                if (args.Length == 1) generator.BuildFirstPrintTrial();
                else generator.AssembleFirstPrintTrial(Path.GetFullPath(args[1]), args.Length == 3);
                return 0;
            }
            catch (Exception ex) { Console.Error.WriteLine(ex); return 1; }
        }
    }
}
