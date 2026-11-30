#include <workshop/concurrency/thread_pool.hpp>

#include <catch2/catch_test_macros.hpp>

#include <atomic>
#include <chrono>
#include <latch>
#include <stdexcept>
#include <thread>
#include <vector>

using workshop::concurrency::ThreadPool;
using namespace std::chrono_literals;

TEST_CASE("every submitted task runs and returns its result") {
    ThreadPool pool{{.workers = 4, .queue_capacity = 2}};

    std::vector<std::future<int>> results;
    for (int i = 0; i < 100; ++i) {
        results.push_back(pool.submit([i] { return i * i; }));
    }

    for (int i = 0; i < 100; ++i) {
        CHECK(results[static_cast<std::size_t>(i)].get() == i * i);
    }
}

TEST_CASE("an exception in a task reaches its future and the worker survives") {
    ThreadPool pool{{.workers = 1, .queue_capacity = 4}};

    auto failed = pool.submit([]() -> int { throw std::runtime_error{"boom"}; });
    auto next = pool.submit([] { return 7; });

    CHECK_THROWS_AS(failed.get(), std::runtime_error);
    CHECK(next.get() == 7);
}

TEST_CASE("workers run tasks at the same time") {
    constexpr std::ptrdiff_t workers = 4;
    ThreadPool pool{{.workers = workers, .queue_capacity = workers}};

    // Each task waits until all of them have started, which only works with real parallelism
    std::latch all_started{workers};
    std::vector<std::future<void>> results;
    for (std::ptrdiff_t i = 0; i < workers; ++i) {
        results.push_back(pool.submit([&] { all_started.arrive_and_wait(); }));
    }

    for (auto& result : results) {
        CHECK(result.wait_for(5s) == std::future_status::ready);
    }
}

TEST_CASE("shutdown runs the queued tasks first") {
    std::atomic<int> done{0};

    ThreadPool pool{{.workers = 2, .queue_capacity = 64}};
    for (int i = 0; i < 50; ++i) {
        std::ignore = pool.submit([&] {
            std::this_thread::sleep_for(1ms);
            ++done;
        });
    }
    pool.shutdown();

    CHECK(done == 50);
    CHECK(pool.stats().completed == 50);
    CHECK_THROWS_AS(pool.submit([] {}), std::logic_error);
}

TEST_CASE("a task submitted while the pool shuts down either runs or is refused") {
    for (int round = 0; round < 200; ++round) {
        ThreadPool pool{{.workers = 2, .queue_capacity = 4}};
        std::vector<std::future<int>> accepted;

        std::jthread producer{[&] {
            for (int i = 0; i < 100; ++i) {
                try {
                    accepted.push_back(pool.submit([i] { return i; }));
                } catch (const std::logic_error&) {
                    return;
                }
            }
        }};
        pool.shutdown();
        producer.join();

        for (auto& result : accepted) {
            REQUIRE(result.wait_for(1s) == std::future_status::ready);
        }
    }
}
