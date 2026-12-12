#[unsafe(no_mangle)]
pub fn add3(x: u32) -> u32 {
    x.wrapping_add(3)
}
