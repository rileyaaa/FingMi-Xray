"""Only public ordinary rendering-control API doubles; no Android or LAN."""
NAMES = {
    "android/media/AudioManager.java": """package android.media;
public class AudioManager {
 public static final int STREAM_MUSIC=3,ADJUST_MUTE=-100,ADJUST_UNMUTE=100;
 public int volume=5,max=10; public boolean mute,unmuteOnVolume,muteChangesIndex;
 public boolean isStreamMute(int stream){return mute;}
 public int getStreamVolume(int stream){return volume;}
 public int getStreamMaxVolume(int stream){return max;}
 public void adjustStreamVolume(int stream,int direction,int flags){
  mute=direction==ADJUST_MUTE;
  if(muteChangesIndex)volume=mute?0:4;
 }
 public void setStreamVolume(int stream,int value,int flags){
  volume=Math.max(0,Math.min(max,value)); if(unmuteOnVolume&&volume>0)mute=false;
 }
}
""",
    "org/jupnp/model/types/UnsignedIntegerFourBytes.java": """package org.jupnp.model.types;
public class UnsignedIntegerFourBytes {}
""",
    "org/jupnp/model/types/UnsignedIntegerTwoBytes.java": """package org.jupnp.model.types;
public class UnsignedIntegerTwoBytes {
 private final Integer value;
 public UnsignedIntegerTwoBytes(long n){value=(int)n;}public Integer getValue(){return value;}
}
""",
    "org/jupnp/support/model/Channel.java": """package org.jupnp.support.model;
public enum Channel {Master}
""",
    "org/jupnp/support/renderingcontrol/lastchange/ChannelMute.java": """package org.jupnp.support.renderingcontrol.lastchange;
public record ChannelMute(org.jupnp.support.model.Channel channel,boolean muted) {}
""",
    "org/jupnp/support/renderingcontrol/lastchange/ChannelVolume.java": """package org.jupnp.support.renderingcontrol.lastchange;
public record ChannelVolume(org.jupnp.support.model.Channel channel,int volume) {}
""",
    "org/jupnp/support/renderingcontrol/lastchange/RenderingControlVariable.java": """package org.jupnp.support.renderingcontrol.lastchange;
public class RenderingControlVariable {
 public record Mute(ChannelMute value) {}
 public record Volume(ChannelVolume value) {}
}
""",
    "org/jupnp/support/renderingcontrol/AbstractAudioRenderingControl.java": """package org.jupnp.support.renderingcontrol;
import java.util.*;
import org.jupnp.model.types.*;
import org.jupnp.support.model.Channel;
public abstract class AbstractAudioRenderingControl {
 public static final UnsignedIntegerFourBytes DEFAULT=new UnsignedIntegerFourBytes();
 public static UnsignedIntegerFourBytes getDefaultInstanceID(){return DEFAULT;}
 public final LastChange events=new LastChange();
 public LastChange getLastChange(){return events;}
 public static class LastChange {
  public final List<Object> values=new ArrayList<>();
  public void setEventedValue(UnsignedIntegerFourBytes id,Object... facts){values.addAll(List.of(facts));}
 }
 public abstract UnsignedIntegerFourBytes[] getCurrentInstanceIds();
 public abstract boolean getMute(UnsignedIntegerFourBytes i,String name);
 public abstract void setMute(UnsignedIntegerFourBytes i,String name,boolean value);
 public abstract UnsignedIntegerTwoBytes getVolume(UnsignedIntegerFourBytes i,String name);
 public abstract void setVolume(UnsignedIntegerFourBytes i,String name,UnsignedIntegerTwoBytes value);
 protected abstract Channel[] getCurrentChannels();
}
"""
}
