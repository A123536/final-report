using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;
using SolidWorks.Interop.sldworks;

namespace VPipeRobotSolidWorks
{
    internal sealed partial class Generator
    {
        private const string PoweredShaft = "R02_D8x74_D_Flat_M4_End_Shaft";
        private const string PoweredWheel = "R02_D60_Powered_D_Bore_Wheel";
        private const string PoweredCentre = "R02_D60_Passive_Bearing_Wheel";
        private const string MotorGear = "R02_45T_Motor_Gear_D6_M3_Retention";
        private const string BearingRetainer = "M5_Passive_Internal_Ring_Envelope";
        private const string WheelBearing = "Bearing619_8_Envelope_19x8x6";
        private const string CentreSleeve = "R02_Centre_Inner_Spacer_12";
        private const string EndScrew = "R02_Drive_M4x7_Button_Screw_Envelope";
        private const string EndWasher = "M5_Shaft_End_Washer";
        private static readonly string[] PoweredStations = {"ID140", "ID150", "ID160", "Insertion"};
        private static readonly Dictionary<string,string> PoweredArms = new Dictionary<string,string> {
            {"M5_Front_Drive_Stop_Seat", "R02_Front_Drive_Arm"},
            {"M5_Front_Opposite_Stop_Seat", "R02_Front_Opposite_Arm"},
            {"V5_Rear_Drive_Rail_Metal", "R02_Rear_Drive_Arm"},
            {"V5_Rear_Opposite_Rail_Metal", "R02_Rear_Opposite_Arm"}
        };
        private static readonly string[] DriveBenchParts = {
            "R02_Front_Drive_Arm", "R02_Front_Opposite_Arm", PoweredShaft, PoweredWheel,
            WheelBearing, BearingRetainer, EndWasher, EndScrew, MotorGear,
            "Gear45_Wheel_D8D_Centered", "JGB37_Gearbox_Eccentric6p8", "Motor_Output_D6_Flat",
            "EncoderEnvelope_D33p8_L13p8", "MotorEnvelope_D32p7_L21p7", "Motor_M3_ScrewSimplified",
            "V3_Motor_Lead", "M5_Drive_Inner_Spacer_11p0", "M5_Drive_Inner_Spacer_4p0",
            "M5_Drive_Inner_Spacer_2p5", "M5_Drive_Inner_Spacer_1p0", "M5_Drive_Inner_Spacer_4p5"
        };

        private Body2 PoweredY(double x, double from, double to, double d)
        {
            return CylinderBody(new V3(x,(from+to)/2,0), Ey, d, to-from);
        }

        private Body2 PoweredZ(double from, double to, double d)
        {
            return CylinderBody(new V3(0,0,(from+to)/2), Ez, d, to-from);
        }

        private static double PoweredAngle(int id)
        {
            double r = Math.Sqrt(id*id/4.0-14*14)-30;
            return 2*Math.Acos(2*r/165)*180/Math.PI;
        }

        private static double PoweredLinkSpan(int id)
        {
            return 80*Math.Sin(PoweredAngle(id)*Math.PI/360);
        }

        private void BuildPoweredParts()
        {
            foreach (var pair in PoweredArms)
            {
                bool drive = pair.Key.Contains("_Drive_");
                double face = drive ? 26.5 : 20;
                Body2 arm = ReadV4Body(pair.Key+".SLDPRT");
                arm = Join(arm, Ring(new V3(0,face-.35,0),Ey,25,16.7,1.1), "outboard bearing outer-race shoulder");
                arm = Cut(arm, PoweredY(0, face, 41, 19.20), "FDM 619/8 bearing seat");
                arm = Cut(arm, PoweredY(0, face+6.24, face+7.14, 20.2), "outer ring groove envelope");
                arm = Cut(arm, PoweredY(165, 38, 52, 8.35), "centre rod printing compensation");
                arm = Cut(arm, PoweredY(125, 28, 43, 10.35), "lock pin printing compensation");
                SaveBodyPart(pair.Value,arm,Blue);
            }

            Body2 shaft = ReadV4Body("V3_DriveShaft_D8_Flat_L74.SLDPRT");
            shaft = Cut(shaft, PoweredZ(-38,-29,3.3), "M4 tap pilot left");
            shaft = Cut(shaft, PoweredZ(29,38,3.3), "M4 tap pilot right");
            SaveBodyPart(PoweredShaft,shaft,Aluminum);
            // Fastener cylinder represents the thread root so engagement does not count as collision.
            var screw = Join(PoweredZ(-7,.05,3.25), PoweredZ(0,2.5,7.1), "M4 button-head envelope");
            SaveBodyPart(EndScrew,screw,Black);

            Body2 motorGear=ReadV4Body("Gear45_Motor_D6D_Centered.SLDPRT");
            Body2 hub=Cut(PoweredZ(3.4,6.5,14),DProfile(6.12,2.57,16),"motor hub D bore");
            motorGear=Join(motorGear,hub,"integral retention hub");
            motorGear=Cut(motorGear,CylinderBody(new V3(5.05,0,5),Ex,2.5,5.1),"radial M3 tap pilot to the flat");
            SaveBodyPart(MotorGear,motorGear,Aluminum);

            Body2 wheel = ReadV4Body("V3_DrivenWheel_D60_W28_D18D.SLDPRT");
            wheel = Join(wheel,PoweredZ(-14,14,19),"fill nominal hub interface");
            wheel = Join(wheel,PoweredZ(-16,16,18),"integrated hub");
            wheel = Cut(wheel,DProfile(8.28,3.66,35),"printed axle D bore");
            SaveBodyPart(PoweredWheel,wheel,Black);

            Body2 center = ReadV4Body("V3_PassiveWheel_D60_W28_D24D.SLDPRT");
            center = Join(center,PoweredZ(-14,14,24.6),"integrated passive wheel hub");
            center = Cut(center,PoweredZ(-15,15,16.7),"passive outer-race shoulder opening");
            foreach (int sign in new[] {-1,1})
            {
                center = Cut(center,CylinderBody(new V3(0,0,10.1*sign),Ez,19.20,8.2),"619/8 socket");
                center = Cut(center,CylinderBody(new V3(0,0,12.8*sign),Ez,20.2,.9),"inside circlip groove");
            }
            SaveBodyPart(PoweredCentre,center,Black);
            SaveBodyPart(CentreSleeve,Ring(new V3(),Ez,10,8.1,12),Aluminum);

            foreach (int id in new[] {140,150,160})
            {
                double span=PoweredLinkSpan(id);
                Body2 link=Box(0,span,-57.3,-51.3,-7,7);
                foreach (double x in new[] {0d,span})
                {
                    link = Join(link,CylinderBody(new V3(x,-54.3,0),Ey,23,6),"fixed-angle link end");
                    link = Cut(link,PoweredY(x,-58,-50,10.35),"fixed pin support bore");
                    link = Cut(link,PoweredY(x,-58,-55.9,14.2),"pin head recess");
                }
                SaveBodyPart("R02_Rigid_Link_ID"+id,link,Gold);
            }
            Body2 coupon=Box(-37,37,-12,12,0,6);
            double[] bearingHoles={18.95,19.10,19.20};
            for(int i=0;i<3;i++)
                coupon=Cut(coupon,CylinderBody(new V3(-24+24*i,0,3),Ez,bearingHoles[i],8),"bearing fit coupon");
            SaveBodyPart("R02_6198_Seat_Coupon",coupon,Blue);
            Body2 dCoupon=Box(-24,24,-10,10,0,7);
            for(int i=0;i<3;i++)
            {
                var bore=DProfile(8.16+.12*i,3.57+.09*i,20);
                if(!bore.ApplyTransform(Transform(Ex,Ey,Ez,new V3(-16+16*i,0,0))))
                    throw new InvalidOperationException("D coupon transform");
                dCoupon=Cut(dCoupon,bore,"shaft fit coupon");
            }
            SaveBodyPart("R02_D_Shaft_Coupon",dCoupon,Blue);
        }

        private sealed class PoweredPlacement
        {
            public string Key, Label;
            public V3 X, Y, Z, Centre;
            public PoweredPlacement(string key, string label, V3 centre, V3 x, V3 y, V3 z)
            { Key=key; Label=label; Centre=centre; X=x; Y=y; Z=z; }
            public PoweredPlacement Along(string key, double offset, bool reverse=false)
            { return new PoweredPlacement(key,key,Centre+Z*offset,X,reverse?Y*-1:Y,reverse?Z*-1:Z); }
        }

        private void EnsurePoweredPart(string key,string source)
        {
            if (!File.Exists(PartPath(key))) Register(key,Path.Combine(source,"parts",key+".SLDPRT"));
            else Register(key);
        }

        private List<PoweredPlacement> PoweredPose(string source, string station)
        {
            var json = new JavaScriptSerializer {MaxJsonLength=10000000};
            var data = json.Deserialize<Dictionary<string,object>>(File.ReadAllText(Path.Combine(source,"V5_Robot_"+station+"_audit.json")));
            var pose = new List<PoweredPlacement>();
            foreach (var row in ((IEnumerable)data["components"]).Cast<Dictionary<string,object>>())
            {
                string key=Path.GetFileNameWithoutExtension((string)row["file"]);
                string label=(string)row["name"];
                if (key.StartsWith("SpringSeated_") || key=="V3_DriveHub_D18D_D8D" || key=="V3_PassiveHub_BearingSeats_D24D")
                    continue;
                double[] t=((IEnumerable)row["transform"]).Cast<object>().Select(Convert.ToDouble).ToArray();
                V3 centre=new V3(t[9],t[10],t[11])*1000;
                V3 x=new V3(t[0],t[1],t[2]),y=new V3(t[3],t[4],t[5]),z=new V3(t[6],t[7],t[8]);
                if (PoweredArms.ContainsKey(key)) key=PoweredArms[key];
                if (key=="V3_DrivenWheel_D60_W28_D18D") key=PoweredWheel;
                if (key=="V3_PassiveWheel_D60_W28_D24D") key=PoweredCentre;
                if (key=="V3_DriveShaft_D8_Flat_L74") key=PoweredShaft;
                if (key=="Gear45_Motor_D6D_Centered") key=MotorGear;
                if (key==WheelBearing && Math.Abs(centre.X)<1)
                    centre=new V3(centre.X, Math.Sign(centre.Y)*9, centre.Z);
                var item=new PoweredPlacement(key,label,centre,x,y,z);
                pose.Add(item);
                if (key==PoweredShaft)
                {
                    pose.Add(item.Along("M5_Drive_Inner_Spacer_11p0",-31.5));
                    pose.Add(item.Along("M5_Drive_Inner_Spacer_4p0",-18));
                    pose.Add(item.Along("M5_Drive_Inner_Spacer_2p5",17.25));
                    pose.Add(item.Along("M5_Drive_Inner_Spacer_1p0",26));
                    pose.Add(item.Along("M5_Drive_Inner_Spacer_4p5",34.75));
                    pose.Add(item.Along(BearingRetainer,-26.69));
                    pose.Add(item.Along(BearingRetainer,33.19));
                    foreach(int direction in new[]{-1,1})
                    {
                        pose.Add(item.Along(EndWasher,direction*37.75));
                        pose.Add(item.Along(EndScrew,direction*38.5,direction<0));
                    }
                }
                if (key==PoweredCentre)
                {
                    pose.Add(item.Along(CentreSleeve,0));
                    foreach(int direction in new[]{-1,1})
                    {
                        pose.Add(item.Along(BearingRetainer,direction*12.8));
                        pose.Add(item.Along("M5_Drive_Inner_Spacer_2p5",direction*13.25));
                    }
                }
            }
            if(station!="Insertion")
            {
                var rear=pose.Single(p=>p.Key=="R02_Rear_Opposite_Arm");
                var front=pose.Single(p=>p.Key=="R02_Front_Drive_Arm");
                V3 a=rear.Centre+rear.X*125, b=front.Centre+front.X*125;
                V3 x=(b-a).Unit(),z=V3.Cross(x,Ey);
                int id=int.Parse(station.Substring(2),CultureInfo.InvariantCulture);
                if(Math.Abs((b-a).Length()-PoweredLinkSpan(id))>.015)
                    throw new InvalidOperationException("Nominal rigid link span does not match existing pose");
                pose.Add(new PoweredPlacement("R02_Rigid_Link_"+station,"RIGID_RUN_LINK",a,x,Ey,z));
                foreach(V3 origin in new[]{a,b})
                    foreach(string key in new[]{"M5_Lock_Fixed_Pin","M5_Lock_Spacer","M5_ISO1234_1p6x16_InstalledEnvelope"})
                        pose.Add(new PoweredPlacement(key,key,origin,x,Ey,z));
            }
            return pose;
        }

        public void BuildPoweredTrial(string source, string onlyStation)
        {
            if (onlyStation==null || onlyStation=="--parts") BuildPoweredParts();
            if (onlyStation=="--parts") return;
            bool driveBench = onlyStation=="--front-drive";
            if (onlyStation!=null && onlyStation!="--remaining" && !driveBench && !PoweredStations.Contains(onlyStation))
                throw new ArgumentException("Unknown station "+onlyStation);
            var stations=driveBench ? new[] {"ID150"} :
                PoweredStations.Where(station=>onlyStation==null || station==onlyStation ||
                    (onlyStation=="--remaining" && !File.Exists(Path.Combine(_root,"R02_Powered_"+station+".SLDASM"))));
            var open=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            try
            {
                foreach (string station in stations)
                {
                    var pose=PoweredPose(source,station);
                    string assemblyName="R02_Powered_"+station;
                    if (driveBench)
                    {
                        pose=pose.Where(p=>p.Centre.X>0 && DriveBenchParts.Contains(p.Key)).ToList();
                        if (pose.Select(p=>p.Key).Distinct().Count()!=DriveBenchParts.Length ||
                            pose.Count(p=>p.Key==WheelBearing)!=2)
                            throw new InvalidOperationException("Incomplete front drive bench");
                        assemblyName="R02_Front_Drive_Bench";
                    }
                    Console.WriteLine("OPEN_POWERED_PARTS "+station);
                    foreach (string key in pose.Select(p=>p.Key).Distinct())
                    {
                        EnsurePoweredPart(key,source);
                        string path=PartPath(key);
                        // A previous assembly close may unload its reference documents.
                        if (_sw.GetOpenDocumentByName(path) != null) continue;
                        int error=0,warning=0;
                        var part=_sw.OpenDoc6(path,1,3,"",ref error,ref warning) as ModelDoc2;
                        if(part==null || error!=0 || !part.GetPathName().Equals(path,StringComparison.OrdinalIgnoreCase))
                            throw new InvalidOperationException("Open component "+key+" "+error);
                        open.Add(path);
                    }
                    var model=(ModelDoc2)_sw.NewDocument(_asmTemplate,0,0,0);
                    if(model==null) throw new InvalidOperationException("No assembly document");
                    try
                    {
                        foreach(var p in pose)
                            Add((AssemblyDoc)model,p.Key,p.Label,p.Centre,p.X,p.Y,p.Z);
                        model.ClearSelection2(true);
                        if(!model.ForceRebuild3(false) || model.SaveAs3(Path.Combine(_root,assemblyName+".SLDASM"),0,1)!=0)
                            throw new InvalidOperationException("Save powered trial "+station);
                        Console.WriteLine("POWERED_POSE "+station+" "+pose.Count);
                    }
                    finally {_sw.CloseDoc(model.GetTitle());}
                }
            }
            finally
            {
                foreach(string path in open)
                {
                    var part=_sw.GetOpenDocumentByName(path) as ModelDoc2;
                    if(part!=null) _sw.CloseDoc(part.GetTitle());
                }
            }
        }
    }

    internal static class BuildPoweredPrintTrial
    {
        [STAThread]
        public static int Main(string[] args)
        {
            try
            {
                if(args.Length<2 || args.Length>3)
                    throw new ArgumentException("Usage: BuildPoweredPrintTrial <stage> <stop-bridge-native> [--parts|--remaining|--front-drive|ID140|ID150|ID160|Insertion]");
                var sw=(SldWorks)Activator.CreateInstance(Type.GetTypeFromProgID("SldWorks.Application.34"));
                string stage=Path.GetFullPath(args[0]),source=Path.GetFullPath(args[1]);
                Directory.CreateDirectory(Path.Combine(stage,"parts"));
                // Sources are copied into the candidate only when they are needed for a new body.
                foreach(string key in new[] {"M5_Front_Drive_Stop_Seat","M5_Front_Opposite_Stop_Seat","V5_Rear_Drive_Rail_Metal",
                    "V5_Rear_Opposite_Rail_Metal","V3_DriveShaft_D8_Flat_L74","V3_DrivenWheel_D60_W28_D18D",
                    "V3_PassiveWheel_D60_W28_D24D","Gear45_Motor_D6D_Centered"})
                {
                    string file=key+".SLDPRT", target=Path.Combine(stage,"parts",file);
                    if(!File.Exists(target)) File.Copy(Path.Combine(source,"parts",file),target);
                }
                new Generator(sw,stage,150).BuildPoweredTrial(source,args.Length==3?args[2]:null);
                return 0;
            }
            catch(Exception ex) {Console.Error.WriteLine(ex); return 1;}
        }
    }
}
