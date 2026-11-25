// port: the 2008 beta mod's effects that the game side signals and the picture shows
// (port_beta.cpp).
#pragma once

namespace PortBeta {

/// How much blood is on the screen now (0..1: it splashes on as Alex consumes someone, stays a
/// moment and runs off) and `seed`, which splash it is (another each time).
float BloodNow(float* seed);

} // namespace PortBeta
