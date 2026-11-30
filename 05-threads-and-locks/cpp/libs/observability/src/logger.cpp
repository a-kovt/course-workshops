#include <workshop/observability/logger.hpp>

#include <chrono>
#include <cstdio>
#include <mutex>
#include <print>
#include <thread>

namespace workshop::observability {

namespace {

std::mutex output;

} // namespace

void Logger::write(std::string_view level, std::string_view message) const {
    const auto now = std::chrono::floor<std::chrono::milliseconds>(std::chrono::system_clock::now());

    std::scoped_lock lock{output};
    std::println(stderr, "{:%T} {:<4} [{}] [thread {}] {}", now, level, component_,
                 std::this_thread::get_id(), message);
}

} // namespace workshop::observability
