class P05Measure extends FrameDouble {
  public static final int RESIZE_MODE_FIT = 0;
  public static final int RESIZE_MODE_FIXED_WIDTH = 1;
  public static final int RESIZE_MODE_FIXED_HEIGHT = 2;
  public static final int RESIZE_MODE_FILL = 3;
  public static final int RESIZE_MODE_ZOOM = 4;
  private static final float MAX_ASPECT_RATIO_DEFORMATION_FRACTION = 0.01f;
    final float videoAspectRatio;
    final int resizeMode;
    final Dispatcher aspectRatioUpdateDispatcher = new Dispatcher();
    static class Dispatcher { void scheduleUpdate(float a,float b,boolean c){} }
    P05Measure(int mode,float ar){ resizeMode=getScaleMode(mode);videoAspectRatio=ar; }
public static int getScaleMode(int index) {
        return index == 1 ? RESIZE_MODE_FILL : index == 2 ? RESIZE_MODE_ZOOM : RESIZE_MODE_FIT;
    }
    @Override protected void onMeasure(int widthMeasureSpec, int heightMeasureSpec) {
    super.onMeasure(widthMeasureSpec, heightMeasureSpec);
    if (videoAspectRatio <= 0) {
      // Aspect ratio not set.
      return;
    }

    int width = getMeasuredWidth();
    int height = getMeasuredHeight();
    float viewAspectRatio = (float) width / height;
    float aspectDeformation = videoAspectRatio / viewAspectRatio - 1;
    if (Math.abs(aspectDeformation) <= MAX_ASPECT_RATIO_DEFORMATION_FRACTION) {
      // We're within the allowed tolerance.
      aspectRatioUpdateDispatcher.scheduleUpdate(videoAspectRatio, viewAspectRatio, false);
      return;
    }

    switch (resizeMode) {
      case RESIZE_MODE_FIXED_WIDTH:
        height = (int) (width / videoAspectRatio);
        break;
      case RESIZE_MODE_FIXED_HEIGHT:
        width = (int) (height * videoAspectRatio);
        break;
      case RESIZE_MODE_ZOOM:
        if (aspectDeformation > 0) {
          width = (int) (height * videoAspectRatio);
        } else {
          height = (int) (width / videoAspectRatio);
        }
        break;
      case RESIZE_MODE_FIT:
        if (aspectDeformation > 0) {
          height = (int) (width / videoAspectRatio);
        } else {
          width = (int) (height * videoAspectRatio);
        }
        break;
      case RESIZE_MODE_FILL:
      default:
        // Ignore target aspect ratio
        break;
    }
    aspectRatioUpdateDispatcher.scheduleUpdate(videoAspectRatio, viewAspectRatio, true);
    super.onMeasure(
        MeasureSpec.makeMeasureSpec(width, MeasureSpec.EXACTLY),
        MeasureSpec.makeMeasureSpec(height, MeasureSpec.EXACTLY));
  }
    public static void main(String[] a) {
        int x=Integer.parseInt(a[0]),y=Integer.parseInt(a[1]);
        float ar=Float.parseFloat(a[2]);
        for(int i=0;i<3;i++){
            P05Measure p=new P05Measure(i,ar);
            p.onMeasure(x,y);
            System.out.println(i+" "+p.getMeasuredWidth()+" "+p.getMeasuredHeight());
        }
    }
}
class FrameDouble {
    int w,h;
    protected void onMeasure(int width,int height){w=width;h=height;}
    int getMeasuredWidth(){return w;}
    int getMeasuredHeight(){return h;}
    static final class MeasureSpec {
        static final int EXACTLY=1;
        static int makeMeasureSpec(int value,int mode){ return value; }
    }
}
