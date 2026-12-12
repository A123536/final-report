using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;
using SolidWorks.Interop.sldworks;
using SolidWorks.Interop.swconst;

namespace VPipeRobotSolidWorks
{
    internal sealed partial class Generator
    {
        private const string ReviewPrefix = "M5_";
        private const string SplitPinKey = "M5_ISO1234_1p6x16_InstalledEnvelope";
        private const string LockPlateKey = "M5_Lock_Strut_Plate";
        private const string LockSliderKey = "M5_Lock_Slider_Pin";
        private const string StopPinKey = "M5_Stop_Shoulder_Pin_D4";
        private const string GearKey = "M5_Wheel_Gear45_Keyed";
        private const string ShaftKey = "M5_Drive_Shaft_D8_L74_Keyed";
        private const string HubKey = "M5_Drive_Hub_D18_Keyed";
        private const string PassiveHubKey = "M5_Passive_Hub_D24_Two_Seats";
        private const string CentreKey = "M5_Center_Axle_D8_L97p8";

        private Dictionary<string, object> preparation;

        private double ReviewValue(string group, string name)
        {
            var section = (Dictionary<string, object>)preparation[group];
            return Convert.ToDouble(section[name]);
        }

        private bool ReinforcedStopAndSocket
        {
            get { return preparation != null && preparation.ContainsKey("bridge_sw7"); }
        }

        private Body2 HexPrismX(double first, double last, double axisY, double flats)
        {
            var origin = new V3(0, axisY, 0);
            Body2 hex = CylinderBody(new V3((first + last) / 2, axisY, 0), Ex,
                2 * flats / Math.Sqrt(3) + .2, last - first);
            for (int index = 0; index < 6; index++)
            {
                double angle = index * Math.PI / 3;
                var y = new V3(0, Math.Cos(angle), Math.Sin(angle));
                var z = V3.Cross(Ex, y);
                Body2 cut = Box(first - 1, last + 1, flats / 2, flats + 1, -flats, flats);
                if (!cut.ApplyTransform(Transform(Ex, y, z, origin)))
                    throw new InvalidOperationException("Hex flat transform");
                hex = Cut(hex, cut, "machine hex flat");
            }
            return hex;
        }

        private double LockAdjusterAxis(double offset)
        {
            return ReinforcedStopAndSocket ? ReviewValue("bridge_sw7", "adjuster_axis_y") : -60.8 - offset;
        }

        private Body2 AxialZ(double first, double last, double diameter)
        {
            return CylinderBody(new V3(0, 0, (first + last) / 2), Ez, diameter, last - first);
        }

        private Body2 AxialY(double x, double first, double last, double diameter)
        {
            return CylinderBody(new V3(x, (first + last) / 2, 0), Ey, diameter, last - first);
        }

        private Body2 ShiftY(Body2 body, double y)
        {
            if (!body.ApplyTransform(Transform(Ex, Ey, Ez, new V3(0, y, 0))))
                throw new InvalidOperationException("Could not offset locking hardware");
            return body;
        }

        private void BuildReviewLock()
        {
            double extra = ReviewValue("lock", "new_spacer_length") - ReviewValue("lock", "old_spacer_length");
            double axis = LockAdjusterAxis(extra);
            Body2 plate = ShiftY(ReadV4Body("V5_Lock_Strut_Plate_Metal.SLDPRT"), -extra);
            Body2 nut;
            double fixedSeat = -56.8 - extra;
            double fixedHeadFace = -58.1 - extra;
            if (ReinforcedStopAndSocket)
            {
                // Restore the original drilled volume before moving the tap pilot.
                plate = Join(plate, Box(52, 56, -64, -58, -2, 2), "restore undrilled adjuster boss");
                plate = Cut(plate, CylinderBody(new V3(54, axis, 0), Ex, 3.3, 6), "offset M4 tap pilot");
                fixedSeat = ReviewValue("bridge_sw7", "fixed_pin_seat_y");
                fixedHeadFace = ReviewValue("bridge_sw7", "fixed_pin_head_face_y");
                plate = Cut(plate, AxialY(0, -57.8, fixedSeat,
                    ReviewValue("bridge_sw7", "fixed_pin_seat_diameter")), "recess fixed pin head clear of socket");
                nut = Cut(HexPrismX(50, 52, axis, 7),
                    CylinderBody(new V3(51, axis, 0), Ex, 3.3, 4), "M4 nut tap pilot");
                BuildSw7Socket(axis);
            }
            else
                nut = ShiftY(ReadV4Body("V5_Lock_M4_JamNut_Envelope.SLDPRT"), -extra);
            SaveBodyPart(LockPlateKey, plate, Aluminum);
            SaveBodyPart("M5_Lock_Jam_Nut_Keepout", nut, Black);
            SaveBodyPart("M5_Lock_Spacer",
                Ring(new V3(0, -44.65 - extra / 2, 0), Ey, 16, 10.3, 12.3 + extra), Aluminum);
            double splitPinAxis = ReviewValue("lock", "hole_center_y");
            double pinTip = ReviewValue("lock", "pin_tip_y");
            Body2 fixedPin = Join(AxialY(0, fixedSeat - .1, pinTip, 10),
                AxialY(0, fixedHeadFace, fixedSeat, 14), "fixed pin head");
            Body2 slider = Join(AxialY(0, -57 - extra, pinTip, 10),
                Box(-6, 6, -64.1 - extra, -56.9 - extra, -6, 6), "integral slider");
            foreach (var item in new[] { new { Key = "M5_Lock_Fixed_Pin", Body = fixedPin },
                                        new { Key = LockSliderKey, Body = slider } })
                SaveBodyPart(item.Key, Cut(item.Body, CylinderBody(new V3(0, splitPinAxis, 0), Ex, 1.5, 12), "split pin drilling"), Black);

            double span = 80 * Math.Sin(65 * Math.PI / 180);
            double shoulder = span - 26;
            double headLength = ReviewValue("lock", "adjuster_head_height");
            double headDiameter = ReviewValue("lock", "adjuster_head_od_max");
            // Keep the uncompressed solid 0.02 mm off its contact face.
            Body2 adjuster = Join(CylinderBody(new V3(shoulder + 9.98, axis, 0), Ex, 3, 20),
                CylinderBody(new V3(shoulder - headLength / 2, axis, 0), Ex, headDiameter, headLength),
                "adjuster head and thread core");
            if (ReinforcedStopAndSocket)
                adjuster = Cut(adjuster, HexPrismX(shoulder - headLength - .1, shoulder - headLength + 2.2, axis, 3),
                    "3 mm internal drive socket");
            SaveBodyPart("M5_Lock_M4x20_ISO4762_Core", adjuster, Black);

            // Installation envelope. The two legs are shown folded away from the ear.
            Body2 clip = CylinderBody(new V3(.25, splitPinAxis, 0), Ex, 1.4, 11.3);
            clip = Join(clip, CylinderBody(new V3(-6.3, splitPinAxis, 0), Ex, 3.3, 2), "split pin eye envelope");
            clip = Join(clip, CylinderBody(new V3(5.8, splitPinAxis + 1.45, 0), Ey, 1.4, 3.5), "folded split pin leg envelope");
            SaveBodyPart(SplitPinKey, clip, Gold);
        }

        private void BuildSw7Socket(double axis)
        {
            double face = ReviewValue("bridge_sw7", "socket_end_x");
            double length = ReviewValue("bridge_sw7", "socket_length");
            double bore = ReviewValue("bridge_sw7", "socket_through_bore");
            double hexDepth = ReviewValue("bridge_sw7", "socket_hex_depth");
            Body2 shell = CylinderBody(new V3(face - length / 2, axis, 0), Ex,
                ReviewValue("bridge_sw7", "socket_outer_diameter"), length);
            shell = Cut(shell, CylinderBody(new V3((face + face - length - .2) / 2, axis, 0),
                Ex, bore, length + .2), "through bore over reduced screw head");
            shell = Cut(shell, HexPrismX(face - hexDepth, face + .1, axis,
                ReviewValue("bridge_sw7", "socket_flats")), "SW7 axial engagement");
            double grip = face - length;
            shell = Cut(shell, Box(grip - .1, grip + 12, axis + 4, axis + 5, -5, 5), "external SW8 drive flat");
            shell = Cut(shell, Box(grip - .1, grip + 12, axis - 5, axis - 4, -5, 5), "opposite SW8 drive flat");
            SaveBodyPart("M5_SW7_Through_Socket", shell, Black);
        }

        private void BuildReviewWheels()
        {
            double shaftEnd = ReviewValue("driven", "shaft_length") / 2;
            double pad = ReviewValue("driven", "bearing_ring_thrust_face_od");
            double gearCenter = ReviewValue("driven", "gear_key_center");
            double hubLength = ReviewValue("driven", "hub_length");
            Body2 shaft = AxialZ(-shaftEnd, shaftEnd, 8);
            shaft = Cut(shaft, Box(-1, 1, 2.8, 4.5, -6, 6), "wheel hub keyseat");
            shaft = Cut(shaft, Box(-1, 1, 2.8, 4.5, gearCenter - 3, gearCenter + 3), "gear keyseat");
            shaft = Cut(shaft, AxialZ(-shaftEnd - 1, -shaftEnd + 8, 3.3), "negative end M4 pilot");
            shaft = Cut(shaft, AxialZ(shaftEnd - 8, shaftEnd + 1, 3.3), "positive end M4 pilot");
            SaveBodyPart(ShaftKey, shaft, Black);

            Body2 hub = Cut(DProfile(18, 8.25, hubLength), AxialZ(-hubLength, hubLength, 8.08), "hub slide-on bore");
            hub = Cut(hub, Box(-1.025, 1.025, 3.85, 4.88, -hubLength, hubLength), "hub keyway");
            SaveBodyPart(HubKey, hub, Aluminum);
            Body2 gear = ReadV4Body("Gear45_Wheel_D8D_Centered.SLDPRT");
            gear = Cut(gear, AxialZ(-10, 10, 8.12), "gear slide-on bore");
            gear = Cut(gear, Box(-1.025, 1.025, 3.85, 4.88, -10, 10), "gear keyway");
            SaveBodyPart(GearKey, gear, Black);

            foreach (double length in new[] { 1.0, 2.5, 4.0, 4.5, 11.0 })
                SaveBodyPart("M5_Drive_Inner_Spacer_" + length.ToString("0.0", System.Globalization.CultureInfo.InvariantCulture).Replace(".", "p"),
                    Ring(new V3(), Ez, pad, 8.1, length), Aluminum);
            SaveBodyPart("M5_Shaft_End_Washer", Ring(new V3(), Ez, pad, 4.3, 1.5), Black);
            SaveBodyPart("M5_Key_2x2x12", Box(-1, 1, 2.8, 4.8, -6, 6), Black);
            SaveBodyPart("M5_Key_2x2x6", Box(-1, 1, 2.8, 4.8, -3, 3), Black);

            double shoulderId = ReviewValue("passive", "outer_shoulder_id");
            Body2 passiveHub = Cut(DProfile(24, 11.25, 28), AxialZ(-17, 17, shoulderId), "passive hub outer-race shoulder");
            foreach (double sign in new[] { -1.0, 1.0 })
            {
                passiveHub = Cut(passiveHub, CylinderBody(new V3(0, 0, 10.1 * sign), Ez, 19.08, 8.2), "passive bearing pocket");
                passiveHub = Cut(passiveHub, CylinderBody(new V3(0, 0, 12.8 * sign), Ez, 20.2, .9), "passive outer retaining ring groove envelope");
            }
            SaveBodyPart(PassiveHubKey, passiveHub, Aluminum);
            SaveBodyPart("M5_Passive_Inner_Tube", Ring(new V3(), Ez, 10, 8.1, 12), Aluminum);
            SaveBodyPart("M5_Passive_Inner_End_Shims", Ring(new V3(), Ez, 10, 8.1, 1.8), Aluminum);
            SaveBodyPart("M5_Passive_Internal_Ring_Envelope", Ring(new V3(), Ez, 20.15, 16.7, .8), Black);
            SaveBodyPart("M5_Axle_External_Ring_Envelope", Ring(new V3(), Ez, 10.4, 7.2, .6), Black);
            Body2 guide = ReadV4Body("V3_SpringGuide_OD21p8.SLDPRT");
            guide = Cut(guide, AxialZ(11.9, 13.5, 11.2), "spring guide positive ring relief");
            guide = Cut(guide, AxialZ(-13.5, -11.9, 11.2), "spring guide negative ring relief");
            SaveBodyPart("M5_Spring_Guide_Ring_Relief", guide, Aluminum);

            double tip = ReviewValue("center_axle", "positive_axle_shortening_option");
            Body2 axle = ReadV4Body("V4_CenterAxle_D8_L98p25_LocatingPocket.SLDPRT");
            axle = Cut(axle, AxialZ(-48, -46.25 + tip, 10), "positive axle end relief");
            foreach (double sign in new[] { -1.0, 1.0 })
            {
                Body2 groove = Ring(new V3(0, 0, 14.13 * sign), Ez, 10, 7.2, .66);
                axle = Cut(axle, groove, "passive wheel inner ring groove envelope");
            }
            SaveBodyPart(CentreKey, axle, Black);

            foreach (string side in new[] { "Front_Drive", "Front_Opposite", "Rear_Drive", "Rear_Opposite" })
            {
                Body2 rail = ReadV4Body("V5_" + side + "_Rail_Metal.SLDPRT");
                double bearingFace = side.EndsWith("Opposite") ? 20 : 26.5;
                Body2 shoulder = Ring(new V3(0, bearingFace - .35, 0), Ey, 25, 16.7, 1.1);
                rail = Join(rail, shoulder, "integral wheel bearing abutment");
                rail = Cut(rail, AxialY(0, bearingFace, 41, 19.08), "outboard wheel bearing seat");
                double grooveY = bearingFace + 6.24;
                rail = Cut(rail, AxialY(0, grooveY, grooveY + .9, 20.2), "outer ring groove envelope");
                SaveBodyPart(ReviewPrefix + side + "_Wheel_Seat_Trial", rail, Aluminum);
            }
        }

        private void BuildReviewStopsAndCap()
        {
            double first = ReviewValue("stop_pin", "shoulder_start_y");
            double last = ReviewValue("stop_pin", "shoulder_end_y");
            double relief = ReviewValue("stop_pin", "thread_relief_end_y");
            double tip = ReviewValue("stop_pin", "tail_end_y");
            var shoulder = AxialY(155.5, first, last, 4);
            var pin = Join(shoulder, AxialY(155.5, 39.6, 40.35, 6), "stop shoulder head");
            pin = Cut(pin, Box(151, 160, 39.5, 40.36, 2.5, 3.5), "head wrench flat");
            pin = Cut(pin, Box(151, 160, 39.5, 40.36, -3.5, -2.5), "opposite head wrench flat");
            pin = Join(pin, AxialY(155.5, last - .015, relief + .015, 2.9), "thread runout envelope");
            pin = Join(pin, AxialY(155.5, relief, tip, 3), "M4 threaded tail core");
            double slot = ReviewValue("stop_pin", "tail_slot_width") / 2;
            pin = Cut(pin, Box(155.5 - slot, 155.5 + slot,
                tip - ReviewValue("stop_pin", "tail_slot_depth"), tip + 1, -2, 2), "outboard screwdriver slot");
            SaveBodyPart(StopPinKey, pin, Black);
            foreach (string side in new[] { "Front_Drive", "Front_Opposite" })
            {
                Body2 rail = ReadV4Body("V5_" + side + "_Rail_Metal.SLDPRT");
                double entry = ReviewValue("stop_pin", "outer_support_start");
                double face = entry + ReviewValue("stop_pin", "outer_support_relief_depth");
                if (ReinforcedStopAndSocket)
                {
                    rail = Join(rail, Box(143.9, 150.8, 37.8, 46.5, -18, -8.5), "reinforced clevis base");
                    rail = Join(rail, Box(150.7, 154.5, 39.35, 46.5, -18, -8.5), "base step clear of spring");
                    rail = Join(rail, Box(147.3, 154.5, 42.5, 47.7, -17.2, -8.5), "reinforced return leg");
                    rail = Join(rail, Box(147.3, 158.65, entry, 50.5, -14.25, -4.45), "outer bridge root");
                    rail = Join(rail, Box(151.25, 158.65, entry, 50.5, -4.55, 3.50), "pin pad clear of sensor clip");
                    rail = Join(rail, Box(153, 158.65, entry, 50.5, 3.40, 4.70), "positive stop pad ligament");
                    rail = Cut(rail, AxialY(155.5, entry - .2, 51, 3.3), "restore M4 tap pilot through the reinforced pad");
                }
                rail = Cut(rail, AxialY(155.5, entry - .15, face, 4.10), "outboard smooth pin register");
                SaveBodyPart("M5_" + side + "_Stop_Seat", rail, Aluminum);
            }
            var capCenter = new V3(165, 49.8, 0);
            Body2 cap = Ring(capCenter, Ey, 9.5, 8.1, 1.8);
            cap = Join(cap, Ring(new V3(165, 50.5, 0), Ey, 9.5, 4.8, .4), "thick brass cap lip");
            SaveBodyPart("M5_Brass_Magnet_Cap_Thick_Option", cap, Gold);
        }

        private void BuildHarnessSamples()
        {
            // Standalone structural envelopes. Mounting stations stay pending
            // pipe, tether hardware and actual cable routing confirmation.
            Body2 lug = Join(Box(-10, 10, -4, 4, 0, 4), AxialY(0, -4, 4, 14), "metal tether lug");
            lug = Cut(lug, AxialY(0, -5, 5, 5.2), "tether thimble/swivel connection");
            foreach (double x in new[] { -7.0, 7.0 })
                lug = Cut(lug, CylinderBody(new V3(x, 0, 2), Ez, 3.3, 6), "lug mounting holes");
            SaveBodyPart("M5_Tether_Lug_Test_Envelope", lug, Aluminum);
            Body2 gland = Ring(new V3(), Ez, 14, 7.2, 16);
            gland = Cut(gland, Box(-8, 8, .7, 8, -9, 9), "split gland half");
            gland = Join(gland, Box(-12, 12, -4.0, .7, -8, 8), "saddle mounting ears");
            gland = Cut(gland, CylinderBody(new V3(), Ez, 7.2, 18), "restore cable bore");
            foreach (double sign in new[] { -1.0, 1.0 })
                gland = Cut(gland, CylinderBody(new V3(9.5 * sign, -2, 0), Ey, 3.4, 8), "saddle mount clearance");
            SaveBodyPart("M5_External_Cable_Saddle_Test_Envelope", gland, Blue);
            Body2 spi = Cut(Box(-7, 7, -1.5, 1.5, -4, 4),
                CylinderBody(new V3(3.5, 1.5, 0), Ez, 2.0, 10), "soft insert channel");
            spi = Cut(spi, CylinderBody(new V3(-3.5, 0, 0), Ey, 3.4, 5), "SPI clamp attachment");
            SaveBodyPart("M5_SPI_Soft_Line_Clip_Test_Envelope", spi, Blue);
        }

        public void BuildMechanicalPreparation(string arguments)
        {
            LoadReviewParameters(arguments);
            BuildReviewLock();
            BuildReviewWheels();
            BuildReviewStopsAndCap();
            BuildHarnessSamples();
        }

        public void LoadReviewParameters(string path)
        {
            preparation = (Dictionary<string, object>)new JavaScriptSerializer()
                .Deserialize<Dictionary<string, object>>(File.ReadAllText(path))["review_nominals"];
        }

        private static string ComponentKey(Component2 component)
        {
            return Path.GetFileNameWithoutExtension(component.GetPathName());
        }

        private static V3 Basis(double[] transform, int start)
        {
            return new V3(transform[start], transform[start + 1], transform[start + 2]);
        }

        public void ApplyLockAndStopPreparation()
        {
            var lockParts = new Dictionary<string, string> {
                { "V5_Lock_Strut_Plate_Metal", LockPlateKey },
                { "V5_Lock_Fixed_Pin_Steel", "M5_Lock_Fixed_Pin" },
                { "V5_Lock_Slider_Pin_Steel", LockSliderKey },
                { "V5_Lock_Spacer_10p3x16_L12p3", "M5_Lock_Spacer" },
                { "V5_Lock_M4x20_Adjuster_Envelope", "M5_Lock_M4x20_ISO4762_Core" },
                { "V5_Lock_M4_JamNut_Envelope", "M5_Lock_Jam_Nut_Keepout" }
            };
            var stopParts = new Dictionary<string, string> {
                { "V5_StopPin_D4_DoubleShear", StopPinKey },
                { "V5_Front_Drive_Rail_Metal", "M5_Front_Drive_Stop_Seat" },
                { "V5_Front_Opposite_Rail_Metal", "M5_Front_Opposite_Stop_Seat" }
            };
            Register(SplitPinKey);
            string[] assemblies = Directory.GetFiles(_root, "V5_*.SLDASM");
            if (assemblies.Length != 15)
                throw new InvalidOperationException("Expected 15 staged V5 assemblies");
            foreach (string path in assemblies.Where(p => !Path.GetFileName(p).Contains("Lock_Installed") &&
                                                          !Path.GetFileName(p).Contains("Robot_Motion")).OrderBy(p => p))
            {
                string[] deps = (string[])_sw.GetDocumentDependencies2(path, false, false, false);
                bool withLock = false;
                for (int i = 1; i < deps.Length; i += 2)
                {
                    string key = Path.GetFileNameWithoutExtension(deps[i]);
                    string replacement;
                    if (lockParts.TryGetValue(key, out replacement))
                        withLock = true;
                    else if (!stopParts.TryGetValue(key, out replacement))
                        replacement = key;
                    string target = PartPath(replacement);
                    if (!File.Exists(target))
                        throw new FileNotFoundException("Missing staged reference", target);
                    if (!deps[i].Equals(target, StringComparison.OrdinalIgnoreCase) &&
                        !_sw.ReplaceReferencedDocument(path, deps[i], target))
                        throw new InvalidOperationException("Could not relink " + deps[i] + " to " + target);
                }
                int error = 0, warning = 0;
                ModelDoc2 clip = null;
                if (withLock)
                {
                    clip = _sw.OpenDoc6(PartPath(SplitPinKey), 1, 3, "", ref error, ref warning);
                    if (clip == null || error != 0)
                        throw new InvalidOperationException("Could not open retainer solid");
                }
                ModelDoc2 model = _sw.OpenDoc6(path, 2, 1, "", ref error, ref warning);
                if (model == null || error != 0)
                    throw new InvalidOperationException("Could not open " + path + " " + error);
                try
                {
                    var assembly = (AssemblyDoc)model;
                    var components = ((object[])assembly.GetComponents(false)).Cast<Component2>().ToArray();
                    if (withLock)
                    {
                        var pins = components.Where(c => ComponentKey(c) == "M5_Lock_Fixed_Pin" || ComponentKey(c) == LockSliderKey).ToArray();
                        if (pins.Length != 2) throw new InvalidOperationException("Lock pins missing");
                        foreach (Component2 pin in pins)
                        {
                            double[] t = (double[])pin.Transform2.ArrayData;
                            Add(assembly, SplitPinKey, "ISO1234_" + ComponentKey(pin),
                                Basis(t, 9) * 1000, Basis(t, 0), Basis(t, 3), Basis(t, 6));
                        }
                    }
                    model.ClearSelection2(true);
                    if (!model.ForceRebuild3(false) || !model.Save3(1, ref error, ref warning) || error != 0)
                        throw new InvalidOperationException("Rebuild/save failed " + path);
                    Console.WriteLine("REBUILT " + Path.GetFileName(path));
                }
                finally
                {
                    _sw.CloseDoc(model.GetTitle());
                    var openClip = _sw.GetOpenDocumentByName(PartPath(SplitPinKey)) as ModelDoc2;
                    if (openClip != null) _sw.CloseDoc(openClip.GetTitle());
                }
            }
        }

        private void MakeWheelFixture(string file, IEnumerable<ReviewPlacement> placements)
        {
            var entries = placements.ToList();
            var openPaths = new List<string>();
            ModelDoc2 assemblyModel = null;
            try
            {
                foreach (string part in entries.Select(p => p.Key).Distinct())
                {
                    Register(part);
                    int error = 0, warning = 0;
                    string path = PartPath(part);
                    if (_sw.OpenDoc6(path, 1, 3, "", ref error, ref warning) == null || error != 0)
                        throw new InvalidOperationException("Could not preload " + path);
                    openPaths.Add(path);
                }
                assemblyModel = (ModelDoc2)_sw.NewDocument(_asmTemplate, 0, 0, 0);
                if (assemblyModel == null) throw new InvalidOperationException("Could not create fixture");
                var assembly = (AssemblyDoc)assemblyModel;
                foreach (ReviewPlacement item in entries)
                    Add(assembly, item.Key, item.Key, item.Offset, Ex, item.YAxis, V3.Cross(Ex, item.YAxis));
                assemblyModel.ClearSelection2(true);
                if (!assemblyModel.ForceRebuild3(false) || assemblyModel.SaveAs3(Path.Combine(_root, file), 0, 1) != 0)
                    throw new InvalidOperationException("Could not rebuild/save " + file);
                Console.WriteLine("FIXTURE " + file);
            }
            finally
            {
                if (assemblyModel != null) _sw.CloseDoc(assemblyModel.GetTitle());
                foreach (string path in openPaths)
                {
                    var model = _sw.GetOpenDocumentByName(path) as ModelDoc2;
                    if (model != null) _sw.CloseDoc(model.GetTitle());
                }
            }
        }

        private sealed class ReviewPlacement
        {
            internal string Key;
            internal V3 Offset;
            internal V3 YAxis;

            internal ReviewPlacement(string key, double z = 0)
            {
                Key = key;
                Offset = new V3(0, 0, z);
                YAxis = Ey;
            }
        }

        public void MakeWheelPreparationFixtures()
        {
            const string bearing = "Bearing619_8_Envelope_19x8x6";
            const string ring = "M5_Passive_Internal_Ring_Envelope";
            var drive = new[] {
                new ReviewPlacement(ShaftKey), new ReviewPlacement(HubKey), new ReviewPlacement("M5_Key_2x2x12"),
                new ReviewPlacement(GearKey, 22), new ReviewPlacement("M5_Key_2x2x6", 22),
                new ReviewPlacement(bearing, -23), new ReviewPlacement(bearing, 29.5),
                new ReviewPlacement(ring, -26.69), new ReviewPlacement(ring, 33.19),
                new ReviewPlacement("M5_Drive_Inner_Spacer_11p0", -31.5),
                new ReviewPlacement("M5_Drive_Inner_Spacer_4p0", -18),
                new ReviewPlacement("M5_Drive_Inner_Spacer_2p5", 17.25),
                new ReviewPlacement("M5_Drive_Inner_Spacer_1p0", 26),
                new ReviewPlacement("M5_Drive_Inner_Spacer_4p5", 34.75),
                new ReviewPlacement("M5_Shaft_End_Washer", -37.75), new ReviewPlacement("M5_Shaft_End_Washer", 37.75),
                new ReviewPlacement("M5_Rear_Drive_Wheel_Seat_Trial") { YAxis = Ez },
                new ReviewPlacement("M5_Rear_Opposite_Wheel_Seat_Trial") { YAxis = Ez * -1 },
            };
            MakeWheelFixture("M5_Driven_Wheel_Stack.SLDASM", drive);
            var passive = new List<ReviewPlacement> {
                new ReviewPlacement(CentreKey), new ReviewPlacement(PassiveHubKey), new ReviewPlacement("M5_Passive_Inner_Tube")
            };
            foreach (int sign in new[] { -1, 1 })
            {
                passive.Add(new ReviewPlacement(bearing, sign * 9));
                passive.Add(new ReviewPlacement(ring, sign * 12.8));
                passive.Add(new ReviewPlacement("M5_Passive_Inner_End_Shims", sign * 12.9));
                passive.Add(new ReviewPlacement("M5_Axle_External_Ring_Envelope", sign * 14.13));
                passive.Add(new ReviewPlacement("M5_Spring_Guide_Ring_Relief", sign * 27));
            }
            MakeWheelFixture("M5_Passive_Wheel_Stack.SLDASM", passive);
        }

        public void RebuildInstalledLockPoses()
        {
            double[] angles = {130, 124.22906905120631, 116.05992170450224, 107.53026122370662, 106.260204708312};
            string screw = "M5_Lock_M4x20_ISO4762_Core";
            string spacer = "M5_Lock_Spacer";
            string fixedPin = "M5_Lock_Fixed_Pin";
            string[] parts = {LockPlateKey, fixedPin, LockSliderKey, screw, spacer, "M5_Lock_Jam_Nut_Keepout", SplitPinKey};
            for (int index = 0; index < angles.Length; index++)
            {
                string path = Path.Combine(_root, "V5_Lock_Installed_" + index + ".SLDASM");
                File.Copy(Path.Combine(_root, "V5_Robot_Motion.SLDASM"), path, true);
                int error = 0, warning = 0;
                foreach (string key in parts)
                {
                    Register(key);
                    if (_sw.OpenDoc6(PartPath(key), 1, 3, "", ref error, ref warning) == null || error != 0)
                        throw new InvalidOperationException("Lock part open " + key);
                }
                var model = _sw.OpenDoc6(path, 2, 1, "", ref error, ref warning) as ModelDoc2;
                if (model == null || error != 0) throw new InvalidOperationException("Reopen installed lock " + path);
                try
                {
                    Dimension angle = null;
                    for (Feature group = model.FirstFeature() as Feature; group != null; group = group.GetNextFeature() as Feature)
                        if (group.GetTypeName2() == "MateGroup")
                            for (Feature f = group.GetFirstSubFeature() as Feature; f != null; f = f.GetNextSubFeature() as Feature)
                            {
                                var mate = f.GetSpecificFeature2() as Mate2;
                                if (mate != null && mate.Type == 6) angle = mate.DisplayDimension2[0].GetDimension2(0);
                            }
                    if (angle == null) throw new InvalidOperationException("Joint angle mate missing");
                    double beta = angles[index];
                    angle.SystemValue = beta * Math.PI / 180;
                    if (!model.ForceRebuild3(false)) throw new InvalidOperationException("Set installed lock pose");
                    var assembly = (AssemblyDoc)model;
                    var components = ((object[])assembly.GetComponents(false)).Cast<Component2>().ToArray();
                    double[] rear = (double[])components.Single(c => ComponentKey(c) == "V5_Rear_Opposite_Rail_Metal").Transform2.ArrayData;
                    double[] front = (double[])components.Single(c => ComponentKey(c) == "M5_Front_Drive_Stop_Seat").Transform2.ArrayData;
                    V3 a = Basis(rear, 9) * 1000 + Basis(rear, 0) * 125;
                    V3 b = Basis(front, 9) * 1000 + Basis(front, 0) * 125;
                    double span = (b - a).Length();
                    if (Math.Abs(span - 80 * Math.Sin(beta * Math.PI / 360)) > .01)
                        throw new InvalidOperationException("Unexpected lock anchor distance " + span);
                    V3 x = (b - a).Unit(), z = V3.Cross(x, Ey);
                    double maxSpan = 80 * Math.Sin(65 * Math.PI / 180);
                    foreach (string key in new[] {LockPlateKey, fixedPin, "M5_Lock_Jam_Nut_Keepout", spacer, SplitPinKey})
                        Add(assembly, key, key, a, x, Ey, z);
                    foreach (string key in new[] {LockSliderKey, spacer, SplitPinKey})
                        Add(assembly, key, key, b, x, Ey, z);
                    Add(assembly, screw, screw, a + x * (span - maxSpan), x, Ey, z);
                    model.ClearSelection2(true);
                    if (!model.ForceRebuild3(false) || !model.Save3(1, ref error, ref warning) || error != 0)
                        throw new InvalidOperationException("Save installed lock " + path);
                    Console.WriteLine("INSTALLED_LOCK_REBUILT " + beta + " span " + span);
                }
                finally
                {
                    _sw.CloseDoc(model.GetTitle());
                    foreach (string key in parts)
                    {
                        var part = _sw.GetOpenDocumentByName(PartPath(key)) as ModelDoc2;
                        if (part != null) _sw.CloseDoc(part.GetTitle());
                    }
                }
            }
        }

        private object CheckProbe(string label, Body2 probe, Component2 frame, IEnumerable<Component2> components)
        {
            if (!probe.ApplyTransform(frame.Transform2)) throw new InvalidOperationException("Probe transform");
            var hits = new List<object>();
            var unresolved = new List<object>();
            foreach (Component2 component in components)
            {
                if (component.GetSuppression() == 0 || ComponentKey(component) == SplitPinKey)
                    continue;
                var part = component.GetModelDoc2() as PartDoc;
                if (part == null) throw new InvalidOperationException("Unresolved probe target " + component.Name2);
                foreach (Body2 source in ((object[])part.GetBodies2(0, false)).Cast<Body2>())
                {
                    var body = (Body2)source.Copy();
                    if (!body.ApplyTransform(component.Transform2))
                        throw new InvalidOperationException("Component transform " + component.Name2);
                    int error;
                    var common = body.Operations2((int)swBodyOperationType_e.SWBODYINTERSECT, (Body2)probe.Copy(), out error) as object[];
                    if (error != (int)swBodyOperationError_e.swBodyOperationNoError &&
                        error != (int)swBodyOperationError_e.swBodyOperationDisjointBodies &&
                        error != (int)swBodyOperationError_e.swBodyOperationNoIntersect)
                        unresolved.Add(new { component = component.Name2, kernel_error = error });
                    double volume = (common ?? new object[0]).Cast<Body2>()
                        .Sum(b => ((double[])b.GetMassProperties(1))[3] * 1e9);
                    if (volume > 1e-5) hits.Add(new { component = component.Name2, volume_mm3 = volume });
                }
            }
            Console.WriteLine("PROBE " + label + " hits=" + hits.Count + " unresolved=" + unresolved.Count);
            return new { probe = label, interferences = hits, unresolved = unresolved };
        }

        public void CheckLockToolAccess()
        {
            var rows = new List<object>();
            var files = Directory.GetFiles(_root, "V5_Lock_Installed_*.SLDASM").OrderBy(p => p)
                .Concat(new[] { Path.Combine(_root, "V5_Robot_Insertion.SLDASM") });
            foreach (string path in files)
            {
                int error = 0, warning = 0;
                var model = _sw.OpenDoc6(path, 2, 3, "", ref error, ref warning) as ModelDoc2;
                if (model == null || error != 0 || !model.ForceRebuild3(false))
                    throw new InvalidOperationException("Could not reopen " + path);
                try
                {
                    var components = ((object[])((AssemblyDoc)model).GetComponents(false)).Cast<Component2>().ToArray();
                    var tests = new List<object>();
                    foreach (Component2 pin in components.Where(c => ComponentKey(c) == "M5_Lock_Fixed_Pin" || ComponentKey(c) == LockSliderKey))
                    {
                        tests.Add(CheckProbe(ComponentKey(pin) + " straight shank",
                            CylinderBody(new V3(-9.25, -29.4, 0), Ex, 1.4, 40.5), pin, components));
                        tests.Add(CheckProbe(ComponentKey(pin) + " eye handling cylinder",
                            CylinderBody(new V3(-18.1, -29.4, 0), Ex, 3.3, 25.5), pin, components));
                    }
                    Component2 screw = components.Single(c => ComponentKey(c) == "M5_Lock_M4x20_ISO4762_Core");
                    double driveFace = 80 * Math.Sin(65 * Math.PI / 180) - 30;
                    double axis = LockAdjusterAxis(.5);
                    double hexLength = ReinforcedStopAndSocket ? ReviewValue("bridge_sw7", "hex_driver_length") : 260;
                    tests.Add(CheckProbe("3 mm hex shaft toward mouth (" + hexLength + " mm long)",
                        CylinderBody(new V3(driveFace - hexLength / 2 - .02, axis, 0), Ex, 3.47, hexLength), screw, components));
                    Component2 nut = components.Single(c => ComponentKey(c) == "M5_Lock_Jam_Nut_Keepout");
                    var outside = components.Where(c => c != nut && c != screw).ToArray();
                    if (ReinforcedStopAndSocket)
                    {
                        double end = ReviewValue("bridge_sw7", "socket_end_x");
                        double length = ReviewValue("bridge_sw7", "socket_length");
                        double withdrawal = ReviewValue("bridge_sw7", "socket_withdrawal");
                        tests.Add(CheckProbe("SW7 axial socket full insertion and rotation envelope",
                            CylinderBody(new V3(end - (length + withdrawal) / 2, axis, 0), Ex,
                                ReviewValue("bridge_sw7", "socket_swept_diameter"), length + withdrawal),
                            nut, outside));
                        tests.Add(CheckProbe("seated SW7 socket including the modeled screw and nut",
                            ReadV4Body("M5_SW7_Through_Socket.SLDPRT"), nut, components));
                    }
                    else
                        tests.Add(CheckProbe("12 mm wrench jaw at locknut (local radial envelope)",
                            CylinderBody(new V3(51, axis, 0), Ex, 12, 1.9), nut, outside));
                    rows.Add(new { assembly = Path.GetFileName(path), tests = tests });
                }
                finally { _sw.CloseDoc(model.GetTitle()); }
            }
            File.WriteAllText(Path.Combine(_root, "native_lock_access.json"),
                new JavaScriptSerializer { MaxJsonLength = 10000000 }.Serialize(new {
                    scope = ReinforcedStopAndSocket
                        ? "Rigid socket outer sweep with dimensional allowance; actual insertion includes pipe; installed travel poses omit pipe"
                        : "Rigid nominal proxies; test pipe included only in actual insertion pose; wrench shaft and fingers are pending",
                    assemblies = rows
                }));
        }
    }

    internal static class BuildMechanicalPreparation
    {
        [STAThread]
        public static int Main(string[] args)
        {
            try
            {
                if (args.Length < 2 || args.Length > 3)
                    throw new ArgumentException("Usage: BuildMechanicalPreparation <staged model folder> <parameters.json or mode> [parameters.json for lock access]");
                var app = (SldWorks)Activator.CreateInstance(Type.GetTypeFromProgID("SldWorks.Application.34"));
                var generator = new Generator(app, Path.GetFullPath(args[0]), 150);
                if (args[1] == "--apply-lock-and-stop") generator.ApplyLockAndStopPreparation();
                else if (args[1] == "--wheel-fixtures") generator.MakeWheelPreparationFixtures();
                else if (args[1] == "--installed-lock-poses") generator.RebuildInstalledLockPoses();
                else if (args[1] == "--lock-access")
                {
                    if (args.Length == 3) generator.LoadReviewParameters(Path.GetFullPath(args[2]));
                    generator.CheckLockToolAccess();
                }
                else generator.BuildMechanicalPreparation(Path.GetFullPath(args[1]));
                return 0;
            }
            catch (Exception ex) { Console.Error.WriteLine(ex); return 1; }
        }
    }
}
