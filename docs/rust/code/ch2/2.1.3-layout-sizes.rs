use std::mem::{align_of, offset_of, size_of};

#[repr(C)]
struct RouteC { active: bool, id: u64, shard: u8 }

struct RouteRust { active: bool, id: u64, shard: u8 }

#[repr(C)]
struct RouteSorted { id: u64, active: bool, shard: u8 }

fn main() {
    println!("align u8={} u32={} u64={}", align_of::<u8>(), align_of::<u32>(), align_of::<u64>());
    println!("RouteC:      size={} align={}  active@{} id@{} shard@{}",
        size_of::<RouteC>(), align_of::<RouteC>(),
        offset_of!(RouteC, active), offset_of!(RouteC, id), offset_of!(RouteC, shard));
    println!("RouteRust:   size={} align={}  active@{} id@{} shard@{}",
        size_of::<RouteRust>(), align_of::<RouteRust>(),
        offset_of!(RouteRust, active), offset_of!(RouteRust, id), offset_of!(RouteRust, shard));
    println!("RouteSorted: size={} align={}  id@{} active@{} shard@{}",
        size_of::<RouteSorted>(), align_of::<RouteSorted>(),
        offset_of!(RouteSorted, id), offset_of!(RouteSorted, active), offset_of!(RouteSorted, shard));
    let v: Vec<RouteC> = Vec::with_capacity(4);
    println!("array of 3 RouteC = {} bytes", size_of::<[RouteC; 3]>());
    let _ = v;
}
