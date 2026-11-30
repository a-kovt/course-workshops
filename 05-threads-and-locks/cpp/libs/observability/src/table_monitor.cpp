#include <workshop/observability/table_monitor.hpp>

#include <algorithm>
#include <numeric>
#include <print>
#include <string>

namespace workshop::observability {

using philosophers::Report;
using philosophers::Snapshot;
using philosophers::State;

namespace {

char letter(State state) {
    switch (state) {
    case State::thinking:
        return 'T';
    case State::hungry:
        return 'H';
    case State::eating:
        return 'E';
    }
    return '?';
}

std::int64_t total(const Report& report) {
    return std::reduce(report.meals.begin(), report.meals.end(), std::int64_t{0});
}

// The worst-fed philosopher's share of the best-fed one's meals, where 1 is perfectly fair
double fairness(const Report& report) {
    const auto [fewest, most] = std::ranges::minmax(report.meals);
    return most == 0 ? 0.0 : static_cast<double>(fewest) / static_cast<double>(most);
}

} // namespace

void TableMonitor::on_tick(const Snapshot& snapshot) {
    if (!print_ticks_) {
        return;
    }

    std::string states;
    for (const auto state : snapshot.states) {
        states += letter(state);
        states += ' ';
    }

    std::println("{:>6.1f}s | {}| meals {}", static_cast<double>(snapshot.elapsed.count()) / 1000,
                 states, snapshot.meals);
}

void TableMonitor::on_deadlock(const Snapshot& snapshot, const std::vector<int>& cycle) {
    log_.warn("deadlock: a wait-for cycle of {} philosophers lasts over a second", cycle.size());

    const auto seats = static_cast<int>(snapshot.states.size());
    for (const int philosopher : cycle) {
        const int next = (philosopher + 1) % seats;
        log_.warn("philosopher {} holds fork {} and waits for fork {}, held by philosopher {}",
                  philosopher, philosopher, next,
                  snapshot.fork_holders[static_cast<std::size_t>(next)]);
    }
}

void print_report(const Report& report) {
    std::println("\nstrategy {}, {:.1f} s{}", report.strategy,
                 static_cast<double>(report.elapsed.count()) / 1000,
                 report.deadlock ? ", stopped by a deadlock" : "");
    std::println("{:>11} {:>6} {:>13}", "philosopher", "meals", "longest wait");

    for (std::size_t seat = 0; seat < report.meals.size(); ++seat) {
        std::println("{:>11} {:>6} {:>13}", seat, report.meals[seat], report.longest_wait[seat]);
    }
}

void print_comparison(std::span<const Report> reports) {
    std::println("\n{:<8} {:>6} {:>9} {:>13} {:>9}", "strategy", "meals", "fairness",
                 "longest wait", "deadlock");

    for (const auto& report : reports) {
        std::println("{:<8} {:>6} {:>9.2f} {:>13} {:>9}", report.strategy, total(report),
                     fairness(report), std::ranges::max(report.longest_wait),
                     report.deadlock ? "yes" : "no");
    }
}

} // namespace workshop::observability
