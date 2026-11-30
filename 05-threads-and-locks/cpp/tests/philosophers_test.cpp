#include <workshop/philosophers/strategy.hpp>
#include <workshop/philosophers/table.hpp>

#include <catch2/catch_test_macros.hpp>
#include <catch2/generators/catch_generators.hpp>

#include <algorithm>
#include <chrono>
#include <string>

namespace dining = workshop::philosophers;
using namespace std::chrono_literals;

TEST_CASE("a cycle is found when everyone holds the left fork and waits") {
    const dining::Snapshot snapshot{
        .states = std::vector(5, dining::State::hungry),
        .fork_holders = {0, 1, 2, 3, 4},
        .meals = std::vector<std::int64_t>(5, 0),
    };

    CHECK(dining::find_wait_cycle(snapshot).size() == 5);
}

TEST_CASE("no cycle while someone is eating") {
    const dining::Snapshot snapshot{
        .states = {dining::State::eating, dining::State::hungry, dining::State::hungry,
                   dining::State::hungry, dining::State::hungry},
        .fork_holders = {0, 0, 2, 3, 4},
        .meals = std::vector<std::int64_t>(5, 0),
    };

    CHECK(dining::find_wait_cycle(snapshot).empty());
}

TEST_CASE("the naive strategy deadlocks when everyone is hungry at once") {
    // No thinking and a slow reach: all philosophers grab the left fork together
    dining::Table table{5, dining::make_strategy("naive", 5),
                        {.think = 0ms, .eat = 10ms, .reach = 50ms}};

    const auto report = table.run(10s);

    CHECK(report.deadlock);
    CHECK(report.elapsed < 5s);
}

TEST_CASE("the other strategies never deadlock and feed everyone") {
    const std::string strategy = GENERATE("ordered", "waiter", "backoff");
    CAPTURE(strategy);

    // Without any thinking an unfair mutex lets a neighbour starve, so give everyone a pause
    dining::Table table{5, dining::make_strategy(strategy, 5),
                        {.think = 10ms, .eat = 10ms, .reach = 5ms}};

    const auto report = table.run(2s);

    CHECK_FALSE(report.deadlock);
    CHECK(std::ranges::min(report.meals) > 0);
}

TEST_CASE("an unknown strategy is rejected") {
    CHECK_THROWS_AS(dining::make_strategy("telepathy", 5), std::invalid_argument);
}
