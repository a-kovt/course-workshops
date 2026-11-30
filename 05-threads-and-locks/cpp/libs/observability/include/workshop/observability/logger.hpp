#pragma once

#include <format>
#include <string>
#include <string_view>
#include <utility>

namespace workshop::observability {

// Writes one line per event to stderr with the time, level, component, thread and message.
// Lines from different threads never interleave.
class Logger {
public:
    explicit Logger(std::string component) : component_{std::move(component)} {}

    template <typename... Args>
    void info(std::format_string<Args...> format, Args&&... args) const {
        write("INFO", std::format(format, std::forward<Args>(args)...));
    }

    template <typename... Args>
    void warn(std::format_string<Args...> format, Args&&... args) const {
        write("WARN", std::format(format, std::forward<Args>(args)...));
    }

private:
    void write(std::string_view level, std::string_view message) const;

    std::string component_;
};

} // namespace workshop::observability
