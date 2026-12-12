#[repr(C, packed)]
struct RoutePacked { active: bool, id: u64, shard: u8 }

fn main() {
    let r = RoutePacked { active: true, id: 7, shard: 3 };
    let p = &r.id;
    println!("{}", p);
}
