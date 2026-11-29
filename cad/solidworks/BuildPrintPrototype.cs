using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;
using SolidWorks.Interop.sldworks;

namespace VPipeRobotSolidWorks
{
    internal sealed partial class Generator
    {
        private double LockSpan { get { return 80*Math.Sin(65*Math.PI/180); } }

        private void BuildPrototypeParts()
        {
            foreach(string side in new[]{"Front_Drive","Front_Opposite","Rear_Drive","Rear_Opposite"})
            {
                string source=side=="Rear_Opposite"?"V4_Rear_Opposite_Rail_Retention":
                    "V4_"+side+"_Rail_"+(side.StartsWith("Front")?"StopPin":"StopSlot");
                Body2 rail=ReadV4Body(source+".SLDPRT");
                rail=PrototypeStopSupport(rail,side);
                rail=Join(rail,CylinderBody(new V3(125,35,0),Ey,20,7),"reinforced metal locking anchor");
                rail=Cut(rail,CylinderBody(new V3(125,35,0),Ey,10.2,12),"locking pin anchor through hole");
                SaveBodyPart("V5_"+side+"_Rail_Metal",rail,Aluminum);
            }
            Body2 cover=Cut(Box(-38,38,0,8.8,-9.5,9.5),Box(-40,40,-1,7.6,-8.3,8.3),"open channel");
            cover=Cut(cover,CylinderBody(new V3(10,8.2,0),Ey,3.4,5),"cover fastener access");
            SaveBodyPart("V5_Rail_Cover_Print",cover,Blue);
            Body2 bolt=Join(CylinderBody(new V3(0,0,-6),Ez,2.9,12),
                CylinderBody(new V3(0,0,.9),Ez,5.5,1.8),"M3 cover screw");
            SaveBodyPart("V5_Cover_M3x12_Envelope",bolt,Black);
            SaveBodyPart("V5_Cover_M3_Nut_Envelope",Ring(new V3(),Ez,6.4,3.1,2.4),Black);
            SaveBodyPart("V5_Magnet_RetainingCap_Brass",ReadV4Body("V4_Magnet_RetainingCap_PA12.SLDPRT"),Gold);
            Body2 stopPin=Join(CylinderBody(new V3(155.5,43.875,0),Ey,4,7.15),
                CylinderBody(new V3(155.5,39.975,0),Ey,6,.75),"double shear stop pin head");
            stopPin=Join(stopPin,CylinderBody(new V3(155.5,48.95,0),Ey,3,3.1),"M4 threaded tail envelope");
            SaveBodyPart("V5_StopPin_D4_DoubleShear",stopPin,Black);

            Body2 coupon=Box(-62,62,-25,25,0,6);
            for(int i=0;i<5;i++)
            {
                coupon=Cut(coupon,CylinderBody(new V3(-44+22*i,-13,3),Ez,8+.1*i,8),"shaft fit hole");
                coupon=Cut(coupon,CylinderBody(new V3(-44+22*i,11,3),Ez,19+.1*i,8),"bearing fit hole");
            }
            SaveBodyPart("V5_Fit_Coupon_8mm_19mm",coupon,Blue);

            double d=LockSpan;
            Body2 plate=Box(0,d,-44,-38,-5,5);
            foreach(double x in new[]{0.0,d})
                plate=Join(plate,CylinderBody(new V3(x,-41,0),Ey,28,6),"strut end eye");
            plate=Cut(plate,CylinderBody(new V3(0,-41,0),Ey,10.2,8),"left locking pin hole");
            Body2 slot=Box(64,d,-45,-37,-5.1,5.1);
            foreach(double x in new[]{64.0,d})
                slot=Join(slot,CylinderBody(new V3(x,-41,0),Ey,10.2,8),"slider slot end");
            plate=Cut(plate,slot,"release travel slot");
            plate=Join(plate,Box(52,56,-52.3,-43.6,-4,4),"adjuster boss");
            plate=Cut(plate,CylinderBody(new V3(54,-48,0),Ex,3.3,7),"M4 adjuster tap pilot");
            SaveBodyPart("V5_Lock_Strut_Plate_Metal",LockOffset(plate),Aluminum);
            Body2 slider=Join(Box(-6,6,-51.3,-44.1,-6,6),
                CylinderBody(new V3(0,-29.95,0),Ey,10,28.5),"integral slider shoulder pin");
            slider=Cut(slider,CylinderBody(new V3(0,-17.2,0),Ex,1.5,12),"retaining clip cross hole");
            SaveBodyPart("V5_Lock_Slider_Pin_Steel",LockOffset(slider),Black);
            Body2 pin=Join(CylinderBody(new V3(0,-29.9,0),Ey,10,28.4),
                CylinderBody(new V3(0,-44.65,0),Ey,14,1.3),"fixed pin head");
            pin=Cut(pin,CylinderBody(new V3(0,-17.2,0),Ex,1.5,12),"fixed pin clip hole");
            SaveBodyPart("V5_Lock_Fixed_Pin_Steel",LockOffset(pin),Black);
            SaveBodyPart("V5_Lock_Spacer_10p3x16_L12p3",LockOffset(Ring(new V3(0,-31.85,0),Ey,16,10.3,12.3)),Aluminum);
            Body2 screw=Join(CylinderBody(new V3(d-16,-48,0),Ex,3,20),
                CylinderBody(new V3(d-27.1,-48,0),Ex,7.6,2.2),"M4x20 adjustment screw");
            SaveBodyPart("V5_Lock_M4x20_Adjuster_Envelope",LockOffset(screw),Black);
            SaveBodyPart("V5_Lock_M4_JamNut_Envelope",LockOffset(Ring(new V3(51,-48,0),Ex,8,3.3,2)),Black);
            foreach(string key in new[]{"V4_Sensor_Front_Clip_RaisedSeat","JointSensor_Rear_MagnetClip_Clamped_PA12","V3_Strainsleeve"})Register(key);
            Register("V5_Joint_SPI_Lead_D1p6");
        }

        private Body2 LockOffset(Body2 body)
        {
            if(!body.ApplyTransform(Transform(Ex,Ey,Ez,new V3(0,-12.8,0))))
                throw new InvalidOperationException("Lock offset transform");
            return body;
        }

        private Body2 PrototypeStopSupport(Body2 rail,string side)
        {
            bool front=side.StartsWith("Front");
            double y=front?41.8:44.8;
            rail=Join(rail,CylinderBody(new V3(165,y,0),Ey,26,2.8),"reinforced stop eye");
            rail=Cut(rail,CylinderBody(new V3(165,y,0),Ey,8.12,4.8),"restore hinge bore");
            if(front)
            {
                rail=Join(rail,Box(136,144.5,34,43.2,-17,-3.8),"clevis metal spine anchorage");
                rail=Join(rail,Box(144.3,154.5,40,46.5,-17,-8.5),"wide clevis base");
                rail=Join(rail,Box(149,154.5,43.1,50.5,-14,-8.5),"clevis return leg");
                rail=Join(rail,Box(149,154.5,47.5,50.5,-14,-7),"outer clevis bridge");
                rail=Join(rail,Box(151.2,159.9,47.5,50.5,-9,3.5),"outer stop pin support");
                rail=Cut(rail,CylinderBody(new V3(165,49,0),Ey,12.4,5),"central retainer and magnet clearance");
                rail=Cut(rail,CylinderBody(new V3(155.5,41.8,0),Ey,4.1,4.8),"inner stop pin bearing");
                rail=Cut(rail,CylinderBody(new V3(155.5,49,0),Ey,3.3,5),"outer M4 threaded bearing pilot");
            }
            else
            {
                int sign=side.EndsWith("Opposite")?1:-1;
                Body2 tool=null;
                for(int i=0;i<=80;i++)
                {
                    double phi=sign*(50+i*.5)*Math.PI/180;
                    Body2 piece=CylinderBody(new V3(165+9.5*Math.Cos(phi),y,9.5*Math.Sin(phi)),Ey,4.2,5);
                    tool=tool==null?piece:Join(tool,piece,"reinforced stop slot sweep");
                }
                rail=Cut(rail,tool,"reinforced stop slot");
            }
            return rail;
        }

        private static bool ExternalOrDeferred(string name)
        {
            return new[]{"V3_ControlBay","V3_PowerBay","V3_BayCover","STM32F411_","MC33926_","RS485_",
                "Buck24to12_","FuseTerminal_","Bay_M3_","Lid_M3_","V3_PowerLoop","V3_SignalLoop",
                "V3_CameraShell","V3_CameraBezel","CameraLensEnvelope"}.Any(name.StartsWith);
        }

        public void BuildPrintPrototype(string onlyStation=null)
        {
            BuildPrototypeParts();
            foreach(string station in new[]{"ID140","ID150","ID160","Insertion"})
            {
                if(onlyStation!=null && station!=onlyStation)continue;
                string path=Path.Combine(_root,"V5_Robot_"+station+".SLDASM");
                var replacements=new List<string[]>();
                foreach(string side in new[]{"Front_Drive","Front_Opposite","Rear_Drive","Rear_Opposite"})
                    replacements.Add(new[]{side=="Rear_Opposite"?"V4_Rear_Opposite_Rail_Retention":
                        "V4_"+side+"_Rail_"+(side.StartsWith("Front")?"StopPin":"StopSlot"),"V5_"+side+"_Rail_Metal"});
                replacements.Add(new[]{"V4_Magnet_RetainingCap_PA12","V5_Magnet_RetainingCap_Brass"});
                replacements.Add(new[]{"V4_StopPin_M3_ShoulderD2p5","V5_StopPin_D4_DoubleShear"});
                replacements.Add(new[]{"JointSensor_SPI_Lead_Clear_D1p6","V5_Joint_SPI_Lead_D1p6"});
                foreach(string[] pair in replacements)
                {
                    string[] deps=(string[])_sw.GetDocumentDependencies2(path,false,false,false);
                    string previous=deps.Single(p=>p.EndsWith("\\"+pair[0]+".SLDPRT",StringComparison.OrdinalIgnoreCase));
                    if(!_sw.ReplaceReferencedDocument(path,previous,PartPath(pair[1])))throw new InvalidOperationException("Relink "+pair[0]);
                }
                var opened=new List<string>();
                var addedKeys=new List<string>{"V5_Rail_Cover_Print","V5_Cover_M3x12_Envelope","V5_Cover_M3_Nut_Envelope"};
                if(station=="Insertion")addedKeys.AddRange(new[]{"V5_Lock_Strut_Plate_Metal","V5_Lock_Fixed_Pin_Steel",
                    "V5_Lock_M4x20_Adjuster_Envelope","V5_Lock_M4_JamNut_Envelope","V5_Lock_Slider_Pin_Steel","V5_Lock_Spacer_10p3x16_L12p3"});
                foreach(string file in addedKeys.Select(PartPath))
                {
                    int e=0,w=0;ModelDoc2 part=_sw.OpenDoc6(file,1,1,"",ref e,ref w);
                    if(part==null || e!=0)throw new InvalidOperationException("Part open "+file);
                    opened.Add(part.GetTitle());
                }
                int error=0,warning=0;
                ModelDoc2 model=_sw.OpenDoc6(path,2,1,"",ref error,ref warning);
                if(model==null || error!=0)throw new InvalidOperationException("Assembly open "+path);
                try
                {
                    var assembly=(AssemblyDoc)model;
                    var parts=((object[])assembly.GetComponents(false)).Cast<Component2>().ToArray();
                    foreach(Component2 c in parts)
                    {
                        if(ExternalOrDeferred(Path.GetFileName(c.GetPathName())))
                        {c.SetSuppression2(0);if(c.GetSuppression()!=0)throw new InvalidOperationException("Suppress "+c.Name2);}
                    }
                    foreach(Component2 rail in parts.Where(c=>Path.GetFileName(c.GetPathName()).StartsWith("V5_") && Path.GetFileName(c.GetPathName()).Contains("_Rail_Metal")))
                    {
                        AddOnRail(assembly,"V5_Rail_Cover_Print","PRINT_COVER",rail,new V3(72,31.2,0));
                        AddOnRail(assembly,"V5_Cover_M3x12_Envelope","COVER_SCREW",rail,new V3(82,40,0),true);
                        AddOnRail(assembly,"V5_Cover_M3_Nut_Envelope","COVER_NUT",rail,new V3(82,29.8,0),true);
                    }
                    if(station=="Insertion")
                    {
                        Component2 rear=parts.Single(c=>Path.GetFileName(c.GetPathName()).StartsWith("V5_Rear_Opposite_Rail"));
                        double[] t=(double[])rear.Transform2.ArrayData;
                        V3 anchor=new V3(1000*t[9]+125*t[0],0,1000*t[11]+125*t[2]);
                        foreach(string key in new[]{"V5_Lock_Strut_Plate_Metal","V5_Lock_Fixed_Pin_Steel","V5_Lock_M4x20_Adjuster_Envelope","V5_Lock_M4_JamNut_Envelope"})
                            Add(assembly,key,key,anchor,Ex,Ey,Ez);
                        Add(assembly,"V5_Lock_Slider_Pin_Steel","LOCK_SLIDER",anchor+Ex*LockSpan,Ex,Ey,Ez);
                        foreach(double offset in new[]{0.0,LockSpan})
                            Add(assembly,"V5_Lock_Spacer_10p3x16_L12p3","LOCK_SPACER",anchor+Ex*offset,Ex,Ey,Ez);
                    }
                    model.ClearSelection2(true);
                    if(!model.ForceRebuild3(false) || !model.Save3(1,ref error,ref warning) || error!=0)
                        throw new InvalidOperationException("Save prototype "+station);
                    Console.WriteLine("PROTOTYPE_SAVED "+station);
                }
                finally {_sw.CloseDoc(model.GetTitle());foreach(string title in opened)_sw.CloseDoc(title);}
            }
        }

        public void VerifyLockTravel()
        {
            BuildPrototypeParts();
            string[] keys={"V5_Lock_Strut_Plate_Metal","V5_Lock_Fixed_Pin_Steel","V5_Lock_M4x20_Adjuster_Envelope",
                "V5_Lock_M4_JamNut_Envelope","V5_Lock_Slider_Pin_Steel","V5_Lock_Spacer_10p3x16_L12p3"};
            var titles=new List<string>();
            var rows=new List<object>();
            bool passed=true;
            try
            {
                int index=0;
                foreach(double beta in new[]{130.0,124.22906905120631,116.05992170450224,107.53026122370662,106.260204708312})
                {
                    double span=80*Math.Sin(beta*Math.PI/360);
                    foreach(string key in keys)
                    {
                        int e=0,w=0;
                        ModelDoc2 part=_sw.OpenDoc6(PartPath(key),1,1,"",ref e,ref w);
                        if(part==null || e!=0)throw new InvalidOperationException("Lock part open "+key);
                        titles.Add(part.GetTitle());
                    }
                    ModelDoc2 model=(ModelDoc2)_sw.NewDocument(_asmTemplate,0,0,0);
                    if(model==null)throw new InvalidOperationException("New lock assembly");
                    try
                    {
                        var assembly=(AssemblyDoc)model;
                        foreach(string key in new[]{keys[0],keys[1],keys[3]})Add(assembly,key,key,new V3(),Ex,Ey,Ez);
                        Add(assembly,keys[2],"ADJUSTMENT_SCREW",new V3(span-LockSpan,0,0),Ex,Ey,Ez);
                        Add(assembly,keys[4],"SLIDER_PIN",new V3(span,0,0),Ex,Ey,Ez);
                        foreach(double x in new[]{0.0,span})Add(assembly,keys[5],"SPACER",new V3(x,0,0),Ex,Ey,Ez);
                        if(!model.ForceRebuild3(false))throw new InvalidOperationException("Lock rebuild");
                        var manager=assembly.InterferenceDetectionManager;
                        int count=0;
                        try
                        {
                            manager.TreatCoincidenceAsInterference=false;
                            manager.IgnoreHiddenBodies=false;
                            manager.UseTransform=true;
                            foreach(Interference hit in manager.GetInterferences() as object[] ?? new object[0])
                                if(hit.Volume*1e9>1e-5)
                                {
                                    count++;
                                    Console.WriteLine("LOCK_HIT "+string.Join(" / ",((object[])hit.Components).Cast<Component2>().Select(c=>c.Name2))+" "+hit.Volume*1e9);
                                }
                        }
                        finally {manager.Done();}
                        string path=Path.Combine(_root,"V5_Lock_Travel_"+index+".SLDASM");
                        if(model.SaveAs3(path,0,1)!=0)throw new InvalidOperationException("Lock save");
                        model.ShowNamedView2("",7);model.ViewZoomtofit2();
                        if(!model.SaveBMP(Path.ChangeExtension(path,"bmp"),1200,800))throw new InvalidOperationException("Lock preview");
                        rows.Add(new{target_beta_deg=beta,span_mm=span,screw_retraction_mm=LockSpan-span,interferences=count,assembly=Path.GetFileName(path)});
                        if(count!=0)passed=false;
                        Console.WriteLine("LOCK_TRAVEL "+beta+" "+span+" hits "+count);
                        index++;
                    }
                    finally
                    {
                        _sw.CloseDoc(model.GetTitle());
                        foreach(string title in titles)_sw.CloseDoc(title);
                        titles.Clear();
                    }
                }
            }
            finally {foreach(string title in titles)_sw.CloseDoc(title);}
            File.WriteAllText(Path.Combine(_root,"lock_travel_validation.json"),new JavaScriptSerializer().Serialize(new{passed=passed,samples=rows}));
            if(!passed)throw new InvalidOperationException("Lock travel interference");
        }

        private V3 LockAnchor(Component2 rail)
        {
            double[] t=(double[])rail.Transform2.ArrayData;
            return new V3(1000*t[9]+125*t[0],0,1000*t[11]+125*t[2]);
        }

        public void VerifyInstalledLockTravel()
        {
            string[] keys={"V5_Lock_Strut_Plate_Metal","V5_Lock_Fixed_Pin_Steel","V5_Lock_M4x20_Adjuster_Envelope",
                "V5_Lock_M4_JamNut_Envelope","V5_Lock_Slider_Pin_Steel","V5_Lock_Spacer_10p3x16_L12p3"};
            foreach(string key in keys)Register(key);
            var rows=new List<object>();bool passed=true;int index=0;
            foreach(double beta in new[]{130.0,124.22906905120631,116.05992170450224,107.53026122370662,106.260204708312})
            {
                string path=Path.Combine(_root,"V5_Lock_Installed_"+index+".SLDASM");
                File.Copy(Path.Combine(_root,"V5_Robot_Motion.SLDASM"),path,true);
                int error=0,warning=0;
                ModelDoc2 model=_sw.OpenDoc6(path,2,1,"",ref error,ref warning);
                if(model==null || error!=0)throw new InvalidOperationException("Installed lock assembly open");
                var opened=new List<string>();
                try
                {
                    Dimension dimension=null;
                    for(Feature group=(Feature)model.FirstFeature();group!=null;group=(Feature)group.GetNextFeature())
                        if(group.GetTypeName2()=="MateGroup")
                            for(Feature feature=(Feature)group.GetFirstSubFeature();feature!=null;feature=(Feature)feature.GetNextSubFeature())
                            {
                                var mate=feature.GetSpecificFeature2() as Mate2;
                                if(mate!=null && mate.Type==6)dimension=mate.DisplayDimension2[0].GetDimension2(0);
                            }
                    if(dimension==null)throw new InvalidOperationException("Joint angle mate missing");
                    dimension.SystemValue=beta*Math.PI/180;
                    if(!model.ForceRebuild3(false))throw new InvalidOperationException("Installed angle rebuild");
                    var assembly=(AssemblyDoc)model;
                    Component2[] components=((object[])assembly.GetComponents(false)).Cast<Component2>().ToArray();
                    V3 a=LockAnchor(components.Single(c=>Path.GetFileName(c.GetPathName()).StartsWith("V5_Rear_Opposite_Rail")));
                    V3 b=LockAnchor(components.Single(c=>Path.GetFileName(c.GetPathName()).StartsWith("V5_Front_Drive_Rail")));
                    V3 x=(b-a).Unit(),z=V3.Cross(x,Ey).Unit();double span=(b-a).Length();
                    if(Math.Abs(span-80*Math.Sin(beta*Math.PI/360))>.01)throw new InvalidOperationException("Installed anchor span mismatch");
                    foreach(string key in keys)
                    {
                        int e=0,w=0;ModelDoc2 part=_sw.OpenDoc6(PartPath(key),1,1,"",ref e,ref w);
                        if(part==null || e!=0)throw new InvalidOperationException("Lock part open "+key);
                        opened.Add(part.GetTitle());
                    }
                    foreach(string key in new[]{keys[0],keys[1],keys[3]})Add(assembly,key,key,a,x,Ey,z);
                    Add(assembly,keys[2],"ADJUSTMENT_SCREW",a+x*(span-LockSpan),x,Ey,z);
                    Add(assembly,keys[4],"SLIDER_PIN",b,x,Ey,z);
                    foreach(V3 anchor in new[]{a,b})Add(assembly,keys[5],"SPACER",anchor,x,Ey,z);
                    model.ClearSelection2(true);
                    if(!model.ForceRebuild3(false))throw new InvalidOperationException("Installed lock rebuild");
                    var manager=assembly.InterferenceDetectionManager;var hits=new List<object>();
                    try
                    {
                        manager.TreatCoincidenceAsInterference=false;manager.IgnoreHiddenBodies=false;manager.UseTransform=true;
                        foreach(Interference hit in manager.GetInterferences() as object[] ?? new object[0])
                            if(hit.Volume*1e9>1e-5)
                            {
                                string[] names=((object[])hit.Components).Cast<Component2>().Select(c=>c.Name2).ToArray();
                                hits.Add(new{parts=names,volume_mm3=hit.Volume*1e9});
                                Console.WriteLine("INSTALLED_LOCK_HIT "+string.Join(" / ",names)+" "+hit.Volume*1e9);
                            }
                    }
                    finally {manager.Done();}
                    if(!model.Save3(1,ref error,ref warning) || error!=0)throw new InvalidOperationException("Installed lock save");
                    model.ShowNamedView2("",7);model.ViewZoomtofit2();
                    if(!model.SaveBMP(Path.ChangeExtension(path,"bmp"),1200,800))throw new InvalidOperationException("Installed lock preview");
                    rows.Add(new{target_beta_deg=beta,span_mm=span,interferences=hits,assembly=Path.GetFileName(path)});
                    passed=passed && hits.Count==0;
                    Console.WriteLine("INSTALLED_LOCK "+beta+" hits "+hits.Count);index++;
                }
                finally {_sw.CloseDoc(model.GetTitle());foreach(string title in opened)_sw.CloseDoc(title);}
            }
            File.WriteAllText(Path.Combine(_root,"installed_lock_validation.json"),new JavaScriptSerializer().Serialize(new{
                passed=passed,scope="Lock installed on articulated rigid robot; pipe, springs and external harness suppressed",samples=rows}));
            if(!passed)throw new InvalidOperationException("Installed lock interference");
        }
    }

    internal static class BuildPrintPrototype
    {
        [STAThread]
        public static int Main(string[] args)
        {
            try
            {
                var app=(SldWorks)Activator.CreateInstance(Type.GetTypeFromProgID("SldWorks.Application.34"));
                var generator=new Generator(app,Path.GetFullPath(args[0]),150);
                if(args.Length>1 && args[1]=="--installed-lock-test")generator.VerifyInstalledLockTravel();
                else if(args.Length>1 && args[1]=="--lock-test")generator.VerifyLockTravel();
                else generator.BuildPrintPrototype(args.Length>2 && args[1]=="--station"?args[2]:null);
                return 0;
            }
            catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
        }
    }
}
