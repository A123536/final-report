using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;
using SolidWorks.Interop.sldworks;

namespace VPipeRobotSolidWorks
{
    internal static class BuildV4Motion
    {
        private static SldWorks sw;
        private static ModelDoc2 model;
        private static AssemblyDoc assembly;
        private static readonly List<object> mates = new List<object>();

        private static string FileOf(Component2 c) { return Path.GetFileName(c.GetPathName()); }
        private static bool RailIs(Component2 c, string side)
        {
            string name=FileOf(c);
            return new[]{"V4_","V5_","M5_"}.Any(prefix=>name.StartsWith(prefix+side+"_"));
        }
        private static void Float(Component2 c)
        {
            model.ClearSelection2(true);
            if(!c.Select4(false,null,false))throw new InvalidOperationException("Select "+c.Name2);
            assembly.UnfixComponent();
            if(c.IsFixed())throw new InvalidOperationException("Still fixed "+c.Name2);
        }
        private static Mate2 Mate(int type,string name,double distance=0,double angle=0,double low=0,double high=0)
        {
            int error=0;
            Mate2 mate=assembly.AddMate5(type,2,type==5,distance,distance,distance,
                type==10?45:0,type==10?45:0,angle,high,low,false,false,0,out error);
            if(mate==null || (error!=0 && error!=1))throw new InvalidOperationException(name+" error "+error);
            if(mate.GetMateEntityCount()!=2)throw new InvalidOperationException("Mate entities "+name);
            mates.Add(new {name=name,type=type,entities=mate.GetMateEntityCount()});
            model.ClearSelection2(true);
            return mate;
        }
        private static void Lock(Component2 anchor,Component2 c)
        {
            Float(c);
            var data=(SelectData)((SelectionMgr)model.SelectionManager).CreateSelectData();
            data.Mark=1;
            if(!anchor.Select4(false,data,false) || !c.Select4(true,data,false))
                throw new InvalidOperationException("Lock selection "+c.Name2);
            Mate(16,"Rigid_"+c.Name2);
        }
        private static Entity Cylinder(Component2 c,double radius)
        {
            var part=(PartDoc)c.GetModelDoc2();
            foreach(Body2 body in (object[])part.GetBodies2(0,false))
            foreach(Face2 face in (object[])body.GetFaces())
            {
                Surface surface=(Surface)face.GetSurface();
                if(surface.IsCylinder())
                {
                    double[] p=(double[])surface.CylinderParams;
                    if(Math.Abs(p[6]*1000-radius)<.002)
                        return (Entity)c.GetCorresponding(face);
                }
            }
            throw new InvalidOperationException("Cylinder missing "+c.Name2+" R"+radius);
        }
        private static Feature Plane(Component2 c,string english,string chinese)
        {
            var part=(ModelDoc2)c.GetModelDoc2();
            Feature plane=(Feature)part.FirstFeature();
            while(plane!=null && plane.Name!=english && plane.Name!=chinese)
                plane=(Feature)plane.GetNextFeature();
            if(plane==null)throw new InvalidOperationException("Plane "+english+" "+c.Name2);
            return (Feature)c.GetCorresponding(plane);
        }
        private static void Cylinders(Component2 a,double ra,Component2 b,double rb,int type,string name)
        {
            model.ClearSelection2(true);
            if(!Cylinder(a,ra).Select4(false,null) || !Cylinder(b,rb).Select4(true,null))
                throw new InvalidOperationException("Cylinder select "+name);
            Mate(type,name);
        }
        private static Mate2 Planes(Feature a,Feature b,int type,string name,double distance=0,double angle=0,double low=0,double high=0)
        {
            model.ClearSelection2(true);
            if(!a.Select2(false,1) || !b.Select2(true,1))throw new InvalidOperationException("Plane selection "+name);
            return Mate(type,name,distance,angle,low,high);
        }
        [STAThread]
        public static int Main(string[] args)
        {
            try
            {
                sw=(SldWorks)Activator.CreateInstance(Type.GetTypeFromProgID("SldWorks.Application.34"));
                string path=Path.GetFullPath(args[0]);
                int error=0,warning=0;
                model=sw.OpenDoc6(path,2,1,"",ref error,ref warning);
                if(model==null || error!=0)throw new InvalidOperationException("Open "+error);
                assembly=(AssemblyDoc)model;
                var all=((object[])assembly.GetComponents(false)).Cast<Component2>().ToArray();
                foreach(Component2 c in all)
                    if(FileOf(c).StartsWith("TestPipe") || FileOf(c).StartsWith("SpringSeated") ||
                       FileOf(c).StartsWith("V3_PowerLoop") || FileOf(c).StartsWith("V3_SignalLoop"))
                    {
                        c.SetSuppression2(0);
                        if(c.GetSuppression()!=0)throw new InvalidOperationException("Suppression "+c.Name2);
                    }
                var active=all.Where(c=>c.GetSuppression()!=0).ToArray();
                var front=active.Single(c=>RailIs(c,"Front_Opposite"));
                var rear=active.Single(c=>RailIs(c,"Rear_Drive"));
                Func<string,Component2[]> byFile=p=>active.Where(c=>FileOf(c).StartsWith(p)).ToArray();
                var wheels=byFile("V3_DrivenWheel");
                var motorGears=byFile("Motor_Output");
                var passive=byFile("V3_PassiveWheel").Single();
                var masters=new[]{front,rear,passive}.Concat(wheels).Concat(motorGears).ToArray();
                foreach(Component2 c in masters.Where(c=>c!=front))Float(c);
                Cylinders(front,4.06,rear,4.06,1,"Hinge_axis");
                Planes(Plane(front,"Top Plane","上视基准面"),Plane(rear,"Top Plane","上视基准面"),0,"Hinge_axial");
                foreach(Component2 wheel in wheels)
                {
                    double side=((double[])wheel.Transform2.ArrayData)[9];
                    Component2 rail=side>0?front:rear;
                    Cylinders(wheel,30,rail,9.54,1,"Wheel_axis_"+side);
                    Planes(Plane(wheel,"Front Plane","前视基准面"),Plane(rail,"Top Plane","上视基准面"),0,"Wheel_axial_"+side);
                }
                foreach(Component2 gear in motorGears)
                {
                    double side=((double[])gear.Transform2.ArrayData)[9];
                    Component2 rail=side>0?active.Single(c=>RailIs(c,"Front_Drive")):rear;
                    Cylinders(gear,3,rail,6.125,1,"Motor_axis_"+side);
                    Planes(Plane(gear,"Front Plane","前视基准面"),Plane(rail,"Top Plane","上视基准面"),5,"Motor_axial_"+side,.008);
                }
                Cylinders(passive,30,rear,4.06,1,"Passive_axis");
                Planes(Plane(passive,"Front Plane","前视基准面"),Plane(rear,"Top Plane","上视基准面"),0,"Passive_axial");
                foreach(Component2 c in active.Where(c=>!masters.Contains(c)))
                {
                    string name=FileOf(c);
                    double side=((double[])c.Transform2.ArrayData)[9];
                    Component2 anchor=side>1e-8?front:rear;
                    if(name.StartsWith("V4_CenterAxle"))anchor=rear;
                    if(name.StartsWith("V3_DriveHub") || name.StartsWith("V3_DriveShaft") || name.StartsWith("Gear45_Wheel"))
                        anchor=wheels.Single(w=>Math.Sign(((double[])w.Transform2.ArrayData)[9])==Math.Sign(side));
                    if(name.StartsWith("Gear45_Motor"))
                        anchor=motorGears.Single(g=>Math.Sign(((double[])g.Transform2.ArrayData)[9])==Math.Sign(side));
                    if(name.StartsWith("V3_PassiveHub"))anchor=passive;
                    Lock(anchor,c);
                }
                foreach(Component2 wheel in wheels)
                {
                    double side=((double[])wheel.Transform2.ArrayData)[9];
                    Component2 gear=motorGears.Single(g=>Math.Sign(((double[])g.Transform2.ArrayData)[9])==Math.Sign(side));
                    Cylinders(wheel,30,gear,3,10,"Gear_45_45_"+side);
                }
                if(!model.ForceRebuild3(false))throw new InvalidOperationException("Motion rebuild");
                Mate2 angleMate=Planes(Plane(front,"Right Plane","右视基准面"),Plane(rear,"Right Plane","右视基准面"),
                    6,"Joint_angle",0,116.05992170450224*Math.PI/180);
                Dimension angleDimension=angleMate.DisplayDimension2[0].GetDimension2(0);
                double[] f=(double[])front.Transform2.ArrayData;
                var positions=new List<object>();
                foreach(double target in new[]{107.53026122370662,116.05992170450224,124.22906905120631,130.0})
                {
                    angleDimension.SystemValue=target*Math.PI/180;
                    bool solved=model.ForceRebuild3(false);
                    double[] actual=(double[])rear.Transform2.ArrayData;
                    double beta=Math.Acos(Math.Max(-1,Math.Min(1,f[0]*actual[0]+f[1]*actual[1]+f[2]*actual[2])))*180/Math.PI;
                    Console.WriteLine("POSE "+target+" actual "+beta+" solver "+solved);
                    positions.Add(new{target_deg=target,actual_deg=beta,solver_return=solved});
                    if(!solved || Math.Abs(beta-target)>.02)throw new InvalidOperationException("Motion target "+target+" actual "+beta);
                }
                angleDimension.SystemValue=116.05992170450224*Math.PI/180;
                if(!model.ForceRebuild3(false))throw new InvalidOperationException("Restore pose");
                if(!model.Save3(1,ref error,ref warning) || error!=0)throw new InvalidOperationException("Save motion");
                string report=Path.ChangeExtension(path,"motion.json");
                var json=new JavaScriptSerializer{MaxJsonLength=1000000};
                File.WriteAllText(report,json.Serialize(new{mates=mates,pose_checks=positions,
                    fixed_count=active.Count(c=>c.IsFixed()),active_components=active.Length,
                    suppressed_components=all.Length-active.Length}));
                Console.WriteLine("MOTION_SAVED "+mates.Count+" mates");
                return 0;
            }
            catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
            finally {if(model!=null && sw!=null)sw.CloseDoc(model.GetTitle());}
        }
    }
}
