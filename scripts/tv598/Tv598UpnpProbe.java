/* Test-only client in a disposable Android emulator. Never loads product classes. */
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
public final class Tv598UpnpProbe {
  static final String IP="10.0.2.15";
  static URL owned(String value) throws Exception {
    URL u=new URL(value);
    if (!u.getProtocol().equals("http") || !u.getHost().equals(IP) || u.getPort()<1024 || u.getPort()>65535 || !u.getPath().startsWith("/upnp/") || u.getUserInfo()!=null || u.getQuery()!=null || u.getRef()!=null) throw new IOException("NOT_OWN_EMULATOR_UPNP");
    return u;
  }
  static byte[] read(InputStream in) throws Exception {
    ByteArrayOutputStream out=new ByteArrayOutputStream();byte[] b=new byte[4096];int n;
    try { while((n=in.read(b))!=-1) {if(out.size()+n>1048576)throw new IOException("BOUND");out.write(b,0,n);} } finally {in.close();}return out.toByteArray();
  }
  public static void main(String[] a) throws Exception {
    if (a.length==1 && a[0].equals("discover")) {
      // Only the already verified standard emulator interface, never a LAN.
      InetAddress local=InetAddress.getByName(IP);
      if(NetworkInterface.getByInetAddress(local)==null)throw new IOException("EMULATOR_INTERFACE_MISSING");
      Set<String> found=new TreeSet<>();
      try(DatagramSocket s=new DatagramSocket(new InetSocketAddress(local,0))) {
        s.setSoTimeout(1000);
        byte[] q=("M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\nMX: 2\r\nST: urn:schemas-upnp-org:device:MediaRenderer:1\r\n\r\n").getBytes(StandardCharsets.US_ASCII);
        s.send(new DatagramPacket(q,q.length,InetAddress.getByName("239.255.255.250"),1900));
        long end=System.nanoTime()+7000000000L;
        while(System.nanoTime()<end) {
          byte[] b=new byte[16384];DatagramPacket p=new DatagramPacket(b,b.length);
          try{s.receive(p);}catch(SocketTimeoutException e){continue;}
          if(!p.getAddress().getHostAddress().equals(IP))continue;
          String reply=new String(p.getData(),0,p.getLength(),StandardCharsets.US_ASCII);
          if(!reply.startsWith("HTTP/1.1 200"))continue;
          for(String line:reply.split("\r?\n"))if(line.toLowerCase(Locale.ROOT).startsWith("location:")) {
            String value=line.substring(9).trim();owned(value);found.add(value);
          }
        }
      }
      for(String u:found)System.out.println("TV598_LOCATION "+Base64.getEncoder().encodeToString(u.getBytes(StandardCharsets.UTF_8)));
      System.out.println("TV598_DISCOVERY_DONE "+found.size());return;
    }
    if(a.length!=2 && a.length!=4)throw new IOException("ARGS");
    if(!a[0].equals("request"))throw new IOException("MODE");
    HttpURLConnection c=(HttpURLConnection)owned(a[1]).openConnection();
    c.setConnectTimeout(8000);c.setReadTimeout(8000);c.setInstanceFollowRedirects(false);
    if(a.length==4){
      if(!a[2].matches("urn:schemas-upnp-org:service:(AVTransport|RenderingControl):1#[A-Za-z]+"))throw new IOException("ACTION");
      byte[] body=Base64.getDecoder().decode(a[3]);if(body.length>32768)throw new IOException("BODY");
      c.setRequestMethod("POST");c.setDoOutput(true);c.setRequestProperty("Content-Type","text/xml; charset=\"utf-8\"");c.setRequestProperty("SOAPAction","\""+a[2]+"\"");c.setFixedLengthStreamingMode(body.length);
      try(OutputStream out=c.getOutputStream()){out.write(body);}
    }
    try{int code=c.getResponseCode();byte[] b=read(code>=400?c.getErrorStream():c.getInputStream());System.out.println("TV598_HTTP "+code+" "+Base64.getEncoder().encodeToString(b));}finally{c.disconnect();}
  }
}
