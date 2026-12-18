#include "status_policy.h"
#include <cassert>
#include <cstdint>

int main() {
    StatusPolicy status;
    using S = Signal;
    assert(status.observeWifi(0, false, false) == S::None);
    assert(status.observeWifi(6000, false, true) == S::None);
    assert(status.observeWifi(20999, false, true) == S::None);
    assert(status.observeWifi(21000, false, true) == S::WifiError);
    assert(status.observeWifi(26000, false, true) == S::None);
    assert(status.observeWifi(50999, false, true) == S::None);
    assert(status.observeWifi(51000, false, true) == S::WifiError);
    assert(status.observeWifi(51050, true, true) == S::WifiConnected);
    assert(status.observeWifi(51060, true, true) == S::None);
    assert(status.relayResult(52000, false) == S::None);
    assert(status.relayResult(57000, false) == S::RelayError);
    assert(status.relayResult(62000, false) == S::None);
    assert(status.relayResult(63000, true) == S::Reading);
    assert(status.observeWifi(65000, false, true) == S::WifiError);
    assert(status.observeWifi(65010, true, true) == S::WifiConnected);
    assert(status.relayResult(67000, true) == S::Reading);
    status.reset();
    assert(status.observeWifi(UINT32_MAX - 1000, false, true) == S::None);
    assert(status.observeWifi(13998, false, true) == S::None);
    assert(status.observeWifi(13999, false, true) == S::WifiError);
}
