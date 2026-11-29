using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Web.Script.Serialization;
using SolidWorks.Interop.sldworks;
using SolidWorks.Interop.swconst;

namespace VPipeRobotSolidWorks
{
    internal static class PublishPrintPrototype
    {
        private static void Export(SldWorks app,ModelDoc2 model,string output)
        {
            int activationError=0;
            app.ActivateDoc3(model.GetTitle(),false,0,ref activationError);
            var active=app.ActiveDoc as ModelDoc2;
            if(active==null || !active.GetPathName().Equals(model.GetPathName(),StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("Export active document mismatch");
            int error=0,warning=0;
            if(!model.ForceRebuild3(false) || !model.Extension.SaveAs(output,0,1,null,ref error,ref warning) ||
                error!=0 || !File.Exists(output) || new FileInfo(output).Length<100)
                throw new InvalidOperationException("Export "+output+" error "+error);
        }
        [STAThread]
        public static int Main(string[] args)
        {
            try
            {
                var app=(SldWorks)Activator.CreateInstance(Type.GetTypeFromProgID("SldWorks.Application.34"));
                string root=Path.GetFullPath(args[0]),parts=Path.Combine(root,"parts");
                string steps=Path.Combine(root,"part_step"),meshes=Path.Combine(root,"print_mesh_raw");
                Directory.CreateDirectory(steps);Directory.CreateDirectory(meshes);
                string[] printable={"V5_Rail_Cover_Print","V5_Fit_Coupon_8mm_19mm","V4_Sensor_Front_Clip_RaisedSeat",
                    "JointSensor_Rear_MagnetClip_Clamped_PA12","V3_Strainsleeve"};
                var targets=Directory.GetFiles(parts,"V5*.SLDPRT").ToList();
                foreach(string key in printable.Concat(new[]{"V4_CenterAxle_D8_L98p25_LocatingPocket","V3_DriveShaft_D8_Flat_L74","V3_DriveHub_D18D_D8D",
                    "V3_PassiveHub_BearingSeats_D24D","V3_SpringGuide_OD21p8","Gear45_Motor_D6D_Centered","Gear45_Wheel_D8D_Centered"}))
                {
                    string path=Path.Combine(parts,key+".SLDPRT");
                    if(File.Exists(path) && !targets.Contains(path))targets.Add(path);
                }
                var integers=new Dictionary<int,int>();
                foreach(int key in new[]{(int)swUserPreferenceIntegerValue_e.swExportStlUnits,(int)swUserPreferenceIntegerValue_e.swSTLQuality})
                    integers.Add(key,app.GetUserPreferenceIntegerValue(key));
                var toggles=new Dictionary<int,bool>();
                foreach(int key in new[]{(int)swUserPreferenceToggle_e.swSTLBinaryFormat,(int)swUserPreferenceToggle_e.swSTLShowInfoOnSave,
                    (int)swUserPreferenceToggle_e.swSTLDontTranslateToPositive,(int)swUserPreferenceToggle_e.swSTLPreview})
                    toggles.Add(key,app.GetUserPreferenceToggle(key));
                var rows=new List<object>();
                bool restored=true;
                try
                {
                    if(!app.SetUserPreferenceIntegerValue((int)swUserPreferenceIntegerValue_e.swExportStlUnits,(int)swLengthUnit_e.swMM) ||
                       !app.SetUserPreferenceIntegerValue((int)swUserPreferenceIntegerValue_e.swSTLQuality,0))
                        throw new InvalidOperationException("STL unit/quality setting");
                    app.SetUserPreferenceToggle((int)swUserPreferenceToggle_e.swSTLBinaryFormat,true);
                    app.SetUserPreferenceToggle((int)swUserPreferenceToggle_e.swSTLShowInfoOnSave,false);
                    app.SetUserPreferenceToggle((int)swUserPreferenceToggle_e.swSTLDontTranslateToPositive,true);
                    app.SetUserPreferenceToggle((int)swUserPreferenceToggle_e.swSTLPreview,false);
                    if(app.GetUserPreferenceIntegerValue((int)swUserPreferenceIntegerValue_e.swExportStlUnits)!=(int)swLengthUnit_e.swMM ||
                       !app.GetUserPreferenceToggle((int)swUserPreferenceToggle_e.swSTLBinaryFormat) ||
                       !app.GetUserPreferenceToggle((int)swUserPreferenceToggle_e.swSTLDontTranslateToPositive))
                        throw new InvalidOperationException("STL setting readback");
                    foreach(string path in targets.Distinct())
                    {
                        int error=0,warning=0;
                        ModelDoc2 model=app.OpenDoc6(path,1,3,"",ref error,ref warning);
                        if(model==null || error!=0)throw new InvalidOperationException("Part open "+path);
                        try
                        {
                            object[] bodies=((PartDoc)model).GetBodies2(0,false) as object[];
                            if(bodies==null || bodies.Length!=1)throw new InvalidOperationException("Single solid required "+path);
                            var body=(Body2)bodies[0];
                            string key=Path.GetFileNameWithoutExtension(path);
                            Export(app,model,Path.Combine(steps,key+".step"));
                            bool print=printable.Contains(key);
                            if(print)Export(app,model,Path.Combine(meshes,key+".stl"));
                            string sourceHash;
                            using(var sha=SHA256.Create())
                                sourceHash=BitConverter.ToString(sha.ComputeHash(File.ReadAllBytes(path))).Replace("-","").ToLowerInvariant();
                            rows.Add(new{part=key,body_count=bodies.Length,box_m=body.GetBodyBox(),
                                volume_mm3=((double[])body.GetMassProperties(1))[3]*1e9,print_mesh=print,source_sha256=sourceHash});
                            Console.WriteLine("PART_EXPORT "+key+(print?" STL+STEP":" STEP"));
                        }
                        finally {app.CloseDoc(model.GetTitle());}
                    }
                    int e=0,w=0;
                    ModelDoc2 assembly=app.OpenDoc6(Path.Combine(root,"V5_Robot_ID150.SLDASM"),2,3,"",ref e,ref w);
                    if(assembly==null || e!=0)throw new InvalidOperationException("Prototype assembly open");
                    try
                    {
                        foreach(Component2 c in (object[])((AssemblyDoc)assembly).GetComponents(false))
                            if(Path.GetFileName(c.GetPathName()).StartsWith("TestPipe"))c.SetSuppression2(0);
                        Export(app,assembly,Path.Combine(root,"V5_Robot_ID150.step"));
                    }
                    finally {app.CloseDoc(assembly.GetTitle());}
                }
                finally
                {
                    foreach(var item in integers)
                    {
                        app.SetUserPreferenceIntegerValue(item.Key,item.Value);
                        if(app.GetUserPreferenceIntegerValue(item.Key)!=item.Value)restored=false;
                    }
                    foreach(var item in toggles)
                    {
                        app.SetUserPreferenceToggle(item.Key,item.Value);
                        if(app.GetUserPreferenceToggle(item.Key)!=item.Value)restored=false;
                    }
                }
                if(!restored)throw new InvalidOperationException("STL preferences were not restored");
                File.WriteAllText(Path.Combine(root,"part_geometry.json"),new JavaScriptSerializer{MaxJsonLength=1000000}
                    .Serialize(new{units="mm",stl_export_units="mm",user_preferences_restored=restored,parts=rows}));
                return 0;
            }
            catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
        }
    }
}
