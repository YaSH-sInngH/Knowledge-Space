use std::hint::black_box;
fn main() {
    let a: u32 = 7;
    let mut b = a;
    b += 1;
    println!("u32:    a={a} b={b}  &a={:p} &b={:p}", &a, &b);

    let arr = [1u8, 2, 3, 4];
    let mut arr2 = arr;
    arr2[0] = 9;
    println!("array:  arr={arr:?} arr2={arr2:?}  &arr={:p} &arr2={:p}", &arr, &arr2);

    let r1 = &a;
    let r2 = &a;
    println!("refs:   r1={:p} r2={:p} &a={:p} same={}", r1, r2, &a, std::ptr::eq(r1, r2));

    let s1 = String::from("host: a.example");
    let heap_before = s1.as_ptr();
    let frame_before = &s1 as *const String;
    let s2 = s1;
    println!("move:   heap block before={:p} after={:p} same={}", heap_before, s2.as_ptr(), heap_before == s2.as_ptr());
    println!("        String value (the 24 bytes) was at {:p}, now at {:p}", frame_before, &s2);
    let s3 = s2.clone();
    println!("clone:  heap block s2={:p} s3={:p} same={}", s2.as_ptr(), s3.as_ptr(), s2.as_ptr() == s3.as_ptr());

    let v = vec![String::from("a"), String::from("b")];
    let w = v.clone();
    println!("deep:   v[0] heap={:p} w[0] heap={:p}", v[0].as_ptr(), w[0].as_ptr());
    black_box((&v, &w));
}
