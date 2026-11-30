// Runs the dining philosophers with one strategy and prints the table on every tick,
// or runs every strategy and compares them.
// Usage: dining_philosophers [naive|ordered|waiter|backoff|all] [seconds] [seats]

#include <workshop/observability/table_monitor.hpp>
#include <workshop/philosophers/strategy.hpp>
#include <workshop/philosophers/table.hpp>

#include <chrono>
#include <exception>
#include <print>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace {

namespace dining = workshop::philosophers;
using workshop::observability::TableMonitor;

dining::Report dinner(std::string_view strategy, int seats, std::chrono::seconds duration,
                      bool print_ticks) {
    dining::Table table{seats, dining::make_strategy(strategy, seats)};
    TableMonitor monitor{print_ticks};
    return table.run(duration, &monitor);
}

} // namespace

int main(int argc, char* argv[]) try {
    const std::span args{argv, static_cast<std::size_t>(argc)};
    const std::string_view strategy = args.size() > 1 ? args[1] : "all";
    const std::chrono::seconds duration{args.size() > 2 ? std::stoi(args[2]) : 5};
    const int seats = args.size() > 3 ? std::stoi(args[3]) : 5;

    if (strategy != "all") {
        const auto report = dinner(strategy, seats, duration, true);
        workshop::observability::print_report(report);
        return report.deadlock ? 2 : 0;
    }

    std::vector<dining::Report> reports;
    for (const auto name : dining::strategy_names()) {
        std::println("running {} for {}", name, duration);
        reports.push_back(dinner(name, seats, duration, false));
    }
    workshop::observability::print_comparison(reports);
} catch (const std::exception& error) {
    std::println(stderr, "error: {}", error.what());
    return 1;
}
