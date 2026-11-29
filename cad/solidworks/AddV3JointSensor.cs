using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.InteropServices;
using SolidWorks.Interop.sldworks;

namespace VPipeRobotSolidWorks
{
    internal sealed partial class Generator
    {
        private const string JointSensorChip = "AS5048A_HTSP_TSSOP14_ClearanceEnvelope";

        private void BuildJointSensorChip()
        {
            // Datasheet Fig. 41: 6.40 mm lead span, 5.10 mm max body width and
            // 1.20 mm max seated height. Keep the Hall center and PCB plane fixed.
            SaveBodyPart(JointSensorChip, Box(161.8,168.2,50.95,52.15,-2.55,2.55),Black);
        }

        // Dimensions are in the mating rail's coordinates. X=165 is the hinge axis.
        private void BuildJointSensorParts()
        {
            double[] bracketColor=Appearance(.92,.55,.12,0);
            Body2 front=Box(145,151,43.2,45.2,-5.8,5.8);
            foreach(int sign in new[]{-1,1})
            {
                double z=sign*5.45;
                front=Join(front,BoxBody(146.75,41.9,z,3.5,5.1,.8),"front clip cheek");
                front=Join(front,BoxBody(146.75,39.95,sign*4.9,3.5,.9,1.9),"front clip lip");
            }
            front=Join(front,Box(148,151,44.7,53.9,-3.0,3.0),"PCB support riser");
            front=Join(front,Box(150,160.5,52.95,53.9,-3.4,3.4),"PCB foot");
            foreach(int sign in new[]{-1,1})
                front=Cut(front,CylinderBody(new V3(159.2,53.45,sign*2.5),Ey,1.25,2),"PCB mounting pilots");
            SaveBodyPart("JointSensor_Front_Clamped_PA12",ClampBoss(front,42),bracketColor);

            Body2 rear=Box(145,151,46.2,47.15,-5.8,5.8);
            foreach(int sign in new[]{-1,1})
            {
                rear=Join(rear,BoxBody(146.75,45,sign*5.45,3.5,4.3,.8),"rear clip cheek");
                rear=Join(rear,BoxBody(146.75,43.0,sign*4.9,3.5,.7,1.9),"rear clip lip");
            }
            rear=Join(rear,Box(150,161.8,46.35,47.15,-2.2,2.2),"magnet bridge");
            rear=Join(rear,CylinderBody(new V3(165,46.75,0),Ey,8,.8),"magnet cup base");
            rear=Join(rear,Ring(new V3(165,48.3,0),Ey,8,6.08,2.5),"magnet cup wall");
            SaveBodyPart("JointSensor_Rear_MagnetClip_Clamped_PA12",ClampBoss(rear,45),bracketColor);

            Body2 board=Box(157.5,169.5,52.15,52.95,-4,4);
            foreach(int sign in new[]{-1,1})
                board=Cut(board,CylinderBody(new V3(159.2,52.5,sign*2.5),Ey,1.55,2),"PCB through hole");
            SaveBodyPart("JointSensor_CustomPCB_12x8x0p8",board,Green);
            BuildJointSensorChip();
            SaveBodyPart("JointSensor_DiametricMagnet_D6x3",
                CylinderBody(new V3(165,48.65,0),Ey,6,3),Aluminum);
            Body2 screw=CylinderBody(new V3(0,0,.78),Ez,1.2,1.56);
            screw=Join(screw,CylinderBody(new V3(0,0,-.19),Ez,2.15,.4),"M1.4 head");
            SaveBodyPart("JointSensor_M1p4_Screw_Envelope",screw,Black);
            Body2 clamp=CylinderBody(new V3(0,0,1.23),Ez,1.6,2.46);
            clamp=Join(clamp,CylinderBody(new V3(0,0,2.92),Ez,3.3,1),"clamp screw head");
            SaveBodyPart("JointSensor_M2_Clamp_Screw_Envelope",clamp,Black);
            SaveBodyPart("CenterAxle_V3_D8_SensorClearance_L98p25",
                CylinderBody(new V3(0,0,-2.875),Ez,8,98.25),Aluminum);
            Register("JointSensor_SPI_Lead_Clear_D1p6");
        }

        private Body2 ClampBoss(Body2 clip,double y)
        {
            clip=Join(clip,CylinderBody(new V3(146.75,y,6.5),Ez,4.2,1.8),"clamp boss");
            return Cut(clip,CylinderBody(new V3(146.75,y,6.3),Ez,1.65,3.5),"clamp pilot");
        }

        private Component2 AddOnRail(AssemblyDoc assembly, string key, string label,
                                     Component2 rail, V3 localOffset, bool screw=false)
        {
            double[] values=(double[])rail.Transform2.ArrayData;
            var x=new V3(values[0],values[1],values[2]);
            var y=new V3(values[3],values[4],values[5]);
            var z=new V3(values[6],values[7],values[8]);
            var origin=new V3(1000*values[9],1000*values[10],1000*values[11]);
            V3 position=origin+x*localOffset.X+y*localOffset.Y+z*localOffset.Z;
            return screw ? Add(assembly,key,label,position,x,z*-1,y) :
                Add(assembly,key,label,position,x,y,z);
        }

        public void ApplyJointSensor(string path, string sourceParts, bool export,bool upgradeClamps=false)
        {
            BuildJointSensorParts();
            string original="CenterAxle_V3_D8_L104.SLDPRT";
            string replacement=PartPath("CenterAxle_V3_D8_SensorClearance_L98p25");
            if(upgradeClamps)
            {
                foreach(string[] pair in new[]{
                    new[]{"JointSensor_Front_Clip_PA12","JointSensor_Front_Clamped_PA12"},
                    new[]{"JointSensor_Rear_MagnetClip_Clear_PA12","JointSensor_Rear_MagnetClip_Clamped_PA12"}})
                    if(!_sw.ReplaceReferencedDocument(path,PartPath(pair[0]),PartPath(pair[1])))
                        throw new InvalidOperationException("Could not replace clip "+pair[0]);
            }
            else if(!_sw.ReplaceReferencedDocument(path,Path.Combine(sourceParts,original),replacement)
                    && !_sw.ReplaceReferencedDocument(path,Path.Combine(_parts,original),replacement))
                    throw new InvalidOperationException("Unable to replace the unloaded shaft overhang");
            var opened=new List<string>();
            foreach(string part in _partFiles.Values)
            {
                int err=0,warn=0;
                ModelDoc2 loaded=_sw.OpenDoc6(part,1,1,"",ref err,ref warn);
                if(loaded==null || err!=0) throw new InvalidOperationException("Part open failed "+part);
                opened.Add(loaded.GetTitle());
            }
            int error=0, warning=0;
            ModelDoc2 model=_sw.OpenDoc6(path,2,1,"",ref error,ref warning);
            if(model==null || error!=0) throw new InvalidOperationException("Assembly open error "+error);
            try
            {
                var assembly=(AssemblyDoc)model;
                Component2 front=null,rear=null,pipe=null;
                foreach(object item in (object[])assembly.GetComponents(false))
                {
                    var c=(Component2)item;
                    string name=Path.GetFileName(c.GetPathName());
                    if(name.StartsWith("V3_Front_Opposite_Rail_WireRelief")) front=c;
                    if(name.StartsWith("V3_Rear_Drive_Rail_WireRelief")) rear=c;
                    if(name.StartsWith("TestPipe")) pipe=c;
                    if(!upgradeClamps && name.StartsWith("JointSensor_"))
                        throw new InvalidOperationException("Sensor already installed");
                }
                if(front==null || rear==null || pipe==null)throw new InvalidOperationException("Missing mounting reference");
                if(!upgradeClamps)
                {
                    AddOnRail(assembly,"JointSensor_Front_Clamped_PA12","SENSOR_FRONT_ARM_CLIP",front,new V3());
                    AddOnRail(assembly,"JointSensor_CustomPCB_12x8x0p8","SENSOR_CUSTOM_PCB",front,new V3());
                    AddOnRail(assembly,JointSensorChip,"SENSOR_AS5048A",front,new V3());
                    AddOnRail(assembly,"JointSensor_SPI_Lead_Clear_D1p6","SENSOR_SPI_LEAD",front,new V3());
                    foreach(int sign in new[]{-1,1})
                        AddOnRail(assembly,"JointSensor_M1p4_Screw_Envelope","SENSOR_PCB_SCREW_"+sign,
                            front,new V3(159.2,52.14,sign*2.5),true);
                    AddOnRail(assembly,"JointSensor_Rear_MagnetClip_Clamped_PA12","MAGNET_REAR_ARM_CLIP",rear,new V3());
                    AddOnRail(assembly,"JointSensor_DiametricMagnet_D6x3","MAGNET_DIAMETRIC",rear,new V3());
                }
                AddOnRail(assembly,"JointSensor_M2_Clamp_Screw_Envelope","SENSOR_CLAMP_SCREW",
                    front,new V3(146.75,42,5));
                AddOnRail(assembly,"JointSensor_M2_Clamp_Screw_Envelope","MAGNET_CLAMP_SCREW",
                    rear,new V3(146.75,45,5));
                model.ClearSelection2(true);
                if(!model.ForceRebuild3(false))throw new InvalidOperationException("Sensor assembly rebuild failed");
                if(!model.Save3(1,ref error,ref warning) || error!=0)throw new InvalidOperationException("Save error "+error);
                if(export)
                {
                    pipe.Visible=0;
                    model.ShowNamedView2("",7);
                    model.ViewZoomtofit2();
                    if(!model.SaveBMP(Path.Combine(_root,"V3_Sensor_Overview.bmp"),1600,1000))
                        throw new InvalidOperationException("Preview failed");
                    pipe.SetSuppression2(0);
                    if(pipe.GetSuppression()!=0)throw new InvalidOperationException("Pipe suppression failed");
                    model.ForceRebuild3(false);
                    if(!model.Extension.SaveAs(Path.Combine(_root,"V3_Robot_ID150_Sensor.step"),0,1,null,ref error,ref warning)
                        || error!=0) throw new InvalidOperationException("STEP error "+error);
                }
            }
            finally
            {
                _sw.CloseDoc(model.GetTitle());
                foreach(string title in opened)_sw.CloseDoc(title);
            }
        }

    }

    internal static class AddV3JointSensor
    {
        [STAThread]
        public static int Main(string[] args)
        {
            try
            {
                var sw=(SldWorks)Marshal.GetActiveObject("SldWorks.Application.34");
                string path=Path.GetFullPath(args[0]);
                var generator=new Generator(sw,Path.GetDirectoryName(path),150);
                bool upgrade=args[1]=="--clamps";
                generator.ApplyJointSensor(path,upgrade?"":Path.GetFullPath(args[1]),
                    args.Length>2 && args[2]=="--preview",upgrade);
                Console.WriteLine("SENSOR_SAVED "+path);
                return 0;
            }
            catch(Exception e){Console.Error.WriteLine(e);return 1;}
        }
    }
}
