struct Route { active: bool, id: u64, shard: u8 }

fn parse(bytes: &[u8; 10]) -> Route {
    let active = bytes[0] != 0;
    let id = u64::from_le_bytes(bytes[1..9].try_into().unwrap());
    let shard = bytes[9];
    Route { active, id, shard }
}

fn main() {
    let raw = std::fs::read("rec.bin").unwrap();
    let bytes: [u8; 10] = raw.try_into().unwrap();
    let r = parse(&bytes);
    println!("active={} id={} shard={}", r.active, r.id, r.shard);
    println!("in memory: {} bytes, on the wire: {} bytes", std::mem::size_of::<Route>(), bytes.len());
}
