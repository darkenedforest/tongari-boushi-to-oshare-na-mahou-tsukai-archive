using System; using System.IO; using System.Linq; using CGFXModel.Chunks.Texture; using CGFXModel.Utilities;
class DecodeTchnk {
 static void Main(string[] args){foreach(string p in args){byte[] b=File.ReadAllBytes(p);uint fmt=BitConverter.ToUInt32(b,0);int w=BitConverter.ToInt32(b,4),h=BitConverter.ToInt32(b,8);
 if(fmt!=3||b.Length!=16+w*h||BitConverter.ToInt32(b,12)!=b.Length)throw new InvalidDataException(p);
 var outBytes=TextureCodec.ConvertTextureToRGBA(new Utility(null,null,Endianness.Little),b.Skip(16).ToArray(),(DICTObjTexture.Format)13,w,h);
 if(outBytes.Length!=w*h*4)throw new InvalidDataException(p);File.WriteAllBytes(p+".bgra",outBytes);}}
}
