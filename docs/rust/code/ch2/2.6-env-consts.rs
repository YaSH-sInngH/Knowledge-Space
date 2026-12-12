fn main() {
    println!("ARCH={} OS={} FAMILY={}", std::env::consts::ARCH, std::env::consts::OS, std::env::consts::FAMILY);
    println!("pointer width = {} bits, usize = {} bytes", usize::BITS, std::mem::size_of::<usize>());
    if cfg!(target_endian = "little") { println!("little-endian"); } else { println!("big-endian"); }
}
