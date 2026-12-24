import java.util.*;
import com.fongmi.android.tv.utils.TvSearchRecords;
class SearchHarness {
 static int pass,total;
 static void assertThat(boolean ok,String m){if(!ok)throw new AssertionError(m);}
 static void test(String name,Runnable check){total++;try{check.run();pass++;System.out.println("PASS "+name);}catch(Throwable e){System.out.println("FAIL "+name+" "+e.getMessage());}}
 public static void main(String[] args){
  test("valid recent list order and unique",()->assertThat(TvSearchRecords.read("[\" Beta \",\"Alpha\",\"Beta\"]").equals(List.of("Beta","Alpha")),"order"));
  test("literal null old setting",()->assertThat(TvSearchRecords.read("null").isEmpty(),"null"));
  test("malformed old setting",()->assertThat(TvSearchRecords.read("{broken").isEmpty(),"malformed"));
  test("object instead of list",()->assertThat(TvSearchRecords.read("{\"term\":\"A\"}").isEmpty(),"object"));
  test("mixed old list keeps only strings",()->assertThat(TvSearchRecords.read("[null,42,true,{},[],\"A\",\"\",\" B  \"]").equals(List.of("A","B")),"mixed"));
  test("cap nine terms",()->assertThat(TvSearchRecords.read("[\"0\",\"1\",\"2\",\"3\",\"4\",\"5\",\"6\",\"7\",\"8\",\"9\"]").size()==9,"cap"));
  test("new term at head with cap",()->assertThat(TvSearchRecords.record("[\"0\",\"1\",\"2\",\"3\",\"4\",\"5\",\"6\",\"7\",\"8\",\"9\"]","new").equals(List.of("new","0","1","2","3","4","5","6","7")),"cap"));
  test("older term promoted",()->assertThat(TvSearchRecords.record("[\"A\",\"B\"]"," B ").equals(List.of("B","A")),"promotion"));
  test("new term with malformed old setting",()->assertThat(TvSearchRecords.record("null","A").equals(List.of("A")),"old data"));
  test("blank term cannot pollute history",()->assertThat(TvSearchRecords.record("[\"A\"]","  ").equals(List.of("A")),"blank"));
  System.out.println("TV_SEARCH_RECORDS_JSON "+pass+"/"+total);if(pass!=total)System.exit(1);
 }
}
