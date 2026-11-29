using System;
using System.IO;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Web.Script.Serialization;
using SolidWorks.Interop.sldworks;
using SolidWorks.Interop.swconst;

// Read-only inventory. Does not save documents, replace geometry or regenerate the model.
internal static class InspectMotorBaseline
{
    static SldWorks sw;
    static Dictionary<string, object> Record() { return new Dictionary<string, object>(); }
    static ModelDoc2 Open(string path, int type)
    {
        int err = 0, warn = 0;
        ModelDoc2 model = sw.OpenDoc6(path, type, 3, "", ref err, ref warn);
        if (model == null) throw new Exception("Open failed: " + path + " errors=" + err);
        Console.WriteLine("OPEN " + Path.GetFileName(path) + " errors=" + err + " warnings=" + warn);
        return model;
    }
    static List<object> Features(ModelDoc2 model)
    {
        var list = new List<object>();
        Feature f = model.FirstFeature() as Feature;
        for (int i=0; f!=null && i<300; ++i)
        {
            var r=Record(); r["name"]=f.Name; r["type"]=f.GetTypeName2();
            var dims=new List<object>();
            DisplayDimension dd=f.GetFirstDisplayDimension() as DisplayDimension;
            for(int j=0; dd!=null && j<100; ++j)
            {
                Dimension d=dd.GetDimension2(0) as Dimension;
                if(d!=null) { var dr=Record(); dr["name"]=d.FullName; dr["system_value"]=d.SystemValue; dims.Add(dr); }
                dd=f.GetNextDisplayDimension(dd) as DisplayDimension;
            }
            r["dimensions"]=dims; list.Add(r); f=f.GetNextFeature() as Feature;
        }
        return list;
    }
    [STAThread] static int Main(string[] args)
    {
        try
        {
            string root=Path.GetFullPath(args[0]), dest=Path.GetFullPath(args[1]);
            Directory.CreateDirectory(dest);
            sw=(SldWorks)Marshal.GetActiveObject("SldWorks.Application.34");
            var result=Record(); result["revision"]=sw.RevisionNumber(); result["read_only"]=true;
            var parts=new List<object>();
            foreach(string path in Directory.GetFiles(Path.Combine(root,"parts"),"*.SLDPRT"))
            {
                ModelDoc2 model=Open(path,1);
                var r=Record(); r["file"]=path; r["features"]=Features(model);
                r["configurations"]=model.GetConfigurationNames();
                object[] bodies=((PartDoc)model).GetBodies2(0,false) as object[];
                var boxes=new List<object>();
                if(bodies!=null) foreach(object b in bodies) boxes.Add(((Body2)b).GetBodyBox());
                r["body_boxes_m"]=boxes; parts.Add(r);
                sw.CloseDoc(model.GetTitle());
            }
            result["parts"]=parts;
            // Match interactive Open's search directory without rewriting file references.
            sw.SetCurrentWorkingDirectory(Path.Combine(root,"parts"));
            ModelDoc2 asm=Open(Path.Combine(root,"V_Pipe_Robot_Concept_ID150.SLDASM"),2);
            var components=new List<object>();
            object[] items=((AssemblyDoc)asm).GetComponents(false) as object[];
            if(items!=null) foreach(object item in items)
            {
                Component2 c=(Component2)item; var r=Record();
                r["name"]=c.Name2; r["path"]=c.GetPathName(); r["suppression"]=c.GetSuppression();
                r["fixed"]=c.IsFixed(); r["hidden"]=c.IsHidden(false);
                MathTransform t=c.Transform2; r["transform"]=t==null?null:t.ArrayData;
                r["box_m"]=c.GetBox(false,false); components.Add(r);
            }
            result["components"]=components; result["assembly_features"]=Features(asm);
            result["configuration"]=asm.ConfigurationManager.ActiveConfiguration.Name;
            sw.CloseDoc(asm.GetTitle());
            var json=new JavaScriptSerializer(); json.MaxJsonLength=16000000;
            File.WriteAllText(Path.Combine(dest,"baseline_native_inventory.json"),json.Serialize(result));
            Console.WriteLine("READ_ONLY_AUDIT_COMPLETE parts="+parts.Count+" components="+components.Count);
            return 0;
        }
        catch(Exception ex) { Console.Error.WriteLine(ex.ToString()); return 1; }
    }
}
