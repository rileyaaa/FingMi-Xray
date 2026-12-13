// SPDX-License-Identifier: GPL-3.0-only
package com.fongmi.android.tv.bean;
import java.util.Map;
public final class Result {
    final String uri,flag;
    final Map<String,String> headers;
    public Result(String uri,String flag,Map<String,String> headers){this.uri=uri;this.flag=flag;this.headers=Map.copyOf(headers);}
    public static Result empty(){return new Result("","",Map.of());}
    public String getRealUrl(){return uri;} public String getFlag(){return flag;}
    public Map<String,String> getHeader(){return headers;}
    public boolean needParse(){return false;} public Object getDrm(){return null;}
    public String getFormat(){return null;}
    public com.fongmi.android.tv.playback.live.LiveSourceAdmission.Ticket getHeldRemoteStrm(){return null;}
    public boolean hasMsg(){return false;} public String getMsg(){return "";}
}
