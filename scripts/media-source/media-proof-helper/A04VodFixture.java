package org.fingmi593.wholeproof;

/** Fixed authored labels only; does not read Android or perform input. */
final class A04VodFixture {
    record Spec(String title,String prefix) {}

    static Spec exact(String mode) {
        if(mode==null)return null;
        return switch(mode) {
            case "VOD_DETAIL" -> new Spec("Atlas Series 593","");
            case "A04_DETAIL_NORTH" -> new Spec("Atlas Watched North","A04_N:");
            case "A04_DETAIL_SOUTH" -> new Spec("Atlas Watched South","A04_S:");
            default -> null;
        };
    }

}
