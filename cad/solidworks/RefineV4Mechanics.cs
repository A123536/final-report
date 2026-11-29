using System;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using SolidWorks.Interop.sldworks;

namespace VPipeRobotSolidWorks
{
    internal sealed partial class Generator
    {
        private Body2 ReadV4Body(string filename)
        {
            int error = 0, warning = 0;
            ModelDoc2 model = _sw.OpenDoc6(Path.Combine(_parts, filename), 1, 3, "", ref error, ref warning);
            if (model == null || error != 0) throw new InvalidOperationException("Read body " + filename);
            try
            {
                object[] bodies = ((PartDoc)model).GetBodies2(0, false) as object[];
                if (bodies == null || bodies.Length != 1) throw new InvalidOperationException("Expected one body " + filename);
                return (Body2)((Body2)bodies[0]).Copy();
            }
            finally { _sw.CloseDoc(model.GetTitle()); }
        }

        private void BuildV4Mechanics()
        {
            Body2 rail = ReadV4Body("V3_Rear_Opposite_Rail_WireRelief.SLDPRT");
            rail = Join(rail, Ring(new V3(165,48.2,0),Ey,12,8.12,4.2), "axial retention boss");
            rail = Cut(rail, CylinderBody(new V3(160.3,48.2,0),Ex,2.5,4.2), "M3 pilot");
            rail = StopSlot(rail, 1);
            SaveBodyPart("V4_Rear_Opposite_Rail_Retention", rail, Aluminum);
            Body2 drive = StopSlot(ReadV4Body("V3_Rear_Drive_Rail_WireRelief.SLDPRT"), -1);
            SaveBodyPart("V4_Rear_Drive_Rail_StopSlot",drive,Aluminum);
            foreach(string side in new[]{"Drive","Opposite"})
            {
                Body2 front = ReadV4Body("V3_Front_"+side+"_Rail_WireRelief.SLDPRT");
                front = Cut(front,CylinderBody(new V3(157.5,41.8,0),Ey,2.5,4),"stop pin M3 pilot");
                SaveBodyPart("V4_Front_"+side+"_Rail_StopPin",front,Aluminum);
            }
            Body2 pin = CylinderBody(new V3(157.5,39.975,0),Ey,4,.75);
            pin = Join(pin,CylinderBody(new V3(157.5,41.75,0),Ey,2.4,2.8),"stop pin thread envelope");
            pin = Join(pin,CylinderBody(new V3(157.5,44.65,0),Ey,2.5,3),"stop pin shoulder");
            SaveBodyPart("V4_StopPin_M3_ShoulderD2p5",pin,Black);

            Body2 shaft = CylinderBody(new V3(0,0,2.875),Ez,8,98.25);
            shaft = Cut(shaft, CylinderBody(new V3(-3.55,0,48.2),Ex,2.10,1.6), "dog point locating pocket");
            SaveBodyPart("V4_CenterAxle_D8_L98p25_LocatingPocket",shaft,Aluminum);
            Body2 screw = CylinderBody(new V3(0,0,1.625),Ez,2.4,3.25);
            screw = Join(screw,CylinderBody(new V3(0,0,3.625),Ez,2,0.75),"M3 dog point");
            SaveBodyPart("V4_M3x4_DogPoint_Envelope",screw,Black);

            Body2 clip = ReadV4Body("JointSensor_Front_Clamped_PA12.SLDPRT");
            clip = Cut(clip,Box(149.9,161,52.94,54.5,-4,4),"remove previous PCB seat");
            clip = Join(clip,Box(149.8,160.5,53.2,54.15,-3.4,3.4),"raised PCB seat");
            foreach(int sign in new[]{-1,1})
                clip = Cut(clip,CylinderBody(new V3(159.2,53.7,sign*2.5),Ey,1.25,2),"PCB pilots");
            SaveBodyPart("V4_Sensor_Front_Clip_RaisedSeat",clip,Appearance(.92,.55,.12,0));

            Body2 cap = Ring(new V3(165,49.725,0),Ey,9.1,8.1,1.65);
            cap = Join(cap,Ring(new V3(165,50.425,0),Ey,9.1,4.8,.25),"magnet retaining lip");
            SaveBodyPart("V4_Magnet_RetainingCap_PA12",cap,Appearance(.92,.55,.12,0));
        }

        private Body2 StopSlot(Body2 rail, int sign)
        {
            // Two mirrored pins share the stop torque. End clearance is checked
            // separately from the nominal 90..130 degree kinematic range.
            Body2 tool = null;
            for(int index=0;index<=80;index++)
            {
                double phi=sign*(50+index*.5)*Math.PI/180;
                Body2 sample=CylinderBody(new V3(165+7.5*Math.Cos(phi),44.8,7.5*Math.Sin(phi)),Ey,2.7,5);
                tool=tool==null?sample:Join(tool,sample,"stop slot sweep");
            }
            return Cut(rail,tool,"bounded hinge stop slot");
        }

        public void RefineV4()
        {
            BuildV4Mechanics();
            foreach(string station in new[]{"ID140","ID160","Insertion","ID150"})
            {
                string path = Path.Combine(_root,"V4_Robot_"+station+".SLDASM");
                foreach(string[] pair in new[]{
                    new[]{"V3_Rear_Opposite_Rail_WireRelief","V4_Rear_Opposite_Rail_Retention"},
                    new[]{"V3_Rear_Drive_Rail_WireRelief","V4_Rear_Drive_Rail_StopSlot"},
                    new[]{"V3_Front_Drive_Rail_WireRelief","V4_Front_Drive_Rail_StopPin"},
                    new[]{"V3_Front_Opposite_Rail_WireRelief","V4_Front_Opposite_Rail_StopPin"},
                    new[]{"CenterAxle_V3_D8_SensorClearance_L98p25","V4_CenterAxle_D8_L98p25_LocatingPocket"},
                    new[]{"JointSensor_Front_Clamped_PA12","V4_Sensor_Front_Clip_RaisedSeat"}})
                {
                    string[] dependencies = (string[])_sw.GetDocumentDependencies2(path,false,false,false);
                    string previous = dependencies.Single(p=>p.EndsWith("\\"+pair[0]+".SLDPRT",StringComparison.OrdinalIgnoreCase));
                    if(!_sw.ReplaceReferencedDocument(path,previous,PartPath(pair[1])))
                        throw new InvalidOperationException("Replacement failed "+pair[0]);
                }
                foreach(string key in _partFiles.Keys)
                {
                    int e=0,w=0;
                    if(_sw.OpenDoc6(PartPath(key),1,1,"",ref e,ref w)==null || e!=0)
                        throw new InvalidOperationException("New part open "+key);
                }
                int error=0,warning=0;
                ModelDoc2 model=_sw.OpenDoc6(path,2,1,"",ref error,ref warning);
                if(model==null || error!=0)throw new InvalidOperationException("Assembly open "+station);
                try
                {
                    var assembly=(AssemblyDoc)model;
                    Component2[] components=((object[])assembly.GetComponents(false)).Cast<Component2>().ToArray();
                    Component2 rear=components.Single(c=>Path.GetFileName(c.GetPathName()).StartsWith("V4_Rear_Opposite"));
                    Component2 magnetRail=components.Single(c=>Path.GetFileName(c.GetPathName()).StartsWith("V4_Rear_Drive_Rail"));
                    Component2 axle=components.Single(c=>Path.GetFileName(c.GetPathName()).StartsWith("V4_CenterAxle"));
                    double[] b=(double[])rear.Transform2.ArrayData;
                    var x=new V3(b[0],b[1],b[2]);
                    var y=new V3(b[3],b[4],b[5]);
                    var z=new V3(b[6],b[7],b[8]);
                    V3 origin=new V3(b[9]*1000,b[10]*1000,b[11]*1000)+x*165;
                    axle.Transform2=Transform(x,z*-1,y,origin);
                    AddOnRail(assembly,"V4_M3x4_DogPoint_Envelope","CENTER_AXLE_RETAINER",rear,
                        new V3(157.5,48.2,0));
                    Component2 retainer=((object[])assembly.GetComponents(false)).Cast<Component2>()
                        .Single(c=>Path.GetFileName(c.GetPathName()).StartsWith("V4_M3x4"));
                    V3 screwOrigin=new V3(b[9]*1000,b[10]*1000,b[11]*1000)+x*157.5+y*48.2;
                    retainer.Transform2=Transform(y,z,x,screwOrigin);
                    AddOnRail(assembly,"V4_Magnet_RetainingCap_PA12","MAGNET_RETAINING_CAP",magnetRail,new V3());
                    foreach(Component2 front in components.Where(c=>Path.GetFileName(c.GetPathName()).StartsWith("V4_Front_")))
                        AddOnRail(assembly,"V4_StopPin_M3_ShoulderD2p5","HINGE_STOP_PIN",front,new V3());
                    foreach(Component2 c in components)
                    {
                        string file=Path.GetFileName(c.GetPathName());
                        if(file.StartsWith("JointSensor_Custom") || file.StartsWith("AS5048A_") ||
                           file.StartsWith("JointSensor_M1p4"))
                        {
                            double[] t=(double[])c.Transform2.ArrayData;
                            t[10]+=.00025;
                            c.Transform2=(MathTransform)_math.CreateTransform(t);
                        }
                    }
                    model.ClearSelection2(true);
                    if(!model.ForceRebuild3(false) || !model.Save3(1,ref error,ref warning) || error!=0)
                        throw new InvalidOperationException("Assembly save "+station);
                    Console.WriteLine("REFINED "+station);
                }
                finally
                {
                    _sw.CloseDoc(model.GetTitle());
                    foreach(string key in _partFiles.Keys) _sw.CloseDoc(Path.GetFileName(PartPath(key)));
                }
            }
        }
    }

    internal static class RefineV4Mechanics
    {
        [STAThread]
        public static int Main(string[] args)
        {
            try
            {
                var sw=(SldWorks)Activator.CreateInstance(Type.GetTypeFromProgID("SldWorks.Application.34"));
                new Generator(sw,Path.GetFullPath(args[0]),150).RefineV4();
                return 0;
            }
            catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
        }
    }
}
