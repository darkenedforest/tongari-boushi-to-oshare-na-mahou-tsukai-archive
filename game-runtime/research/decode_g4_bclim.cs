using System;
using System.IO;
using System.Linq;
using CGFXModel.Chunks.Texture;
using CGFXModel.Utilities;
class DecodeBclim {
 static void Main(string[] args) {
  foreach (string p in args) {
   byte[] b=File.ReadAllBytes(p); int o=b.Length-40;
   if(o<0||System.Text.Encoding.ASCII.GetString(b,o,4)!="CLIM"||System.Text.Encoding.ASCII.GetString(b,o+20,4)!="imag")throw new InvalidDataException(p);
   int w=BitConverter.ToUInt16(b,b.Length-12),h=BitConverter.ToUInt16(b,b.Length-10),fmt=BitConverter.ToInt32(b,b.Length-8),n=BitConverter.ToInt32(b,b.Length-4);
   if(n!=o||w%8!=0||h%8!=0||w<8||h<8)throw new InvalidDataException(p);
   int codec,size;
   // BCLIM and CGFX use different numerical texture-format identifiers.
   switch(fmt){case 3:codec=5;size=w*h*2;break;case 5:codec=3;size=w*h*2;break;case 7:codec=2;size=w*h*2;break;case 8:codec=4;size=w*h*2;break;case 10:codec=12;size=w*h/2;break;case 11:codec=13;size=w*h;break;default:throw new InvalidDataException("unsupported format "+fmt);}
   if(n!=size)throw new InvalidDataException(p+" size "+n);
   var rgba=TextureCodec.ConvertTextureToRGBA(new Utility(null,null,Endianness.Little),b.Take(n).ToArray(),(DICTObjTexture.Format)codec,w,h);
   if(rgba.Length!=w*h*4)throw new InvalidDataException(p);
   File.WriteAllBytes(p+".bgra",rgba);
  }
 }
}
