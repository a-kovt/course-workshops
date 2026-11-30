#include <workshop/concurrency/bounded_queue.hpp>

#include <catch2/catch_test_macros.hpp>

#include <atomic>
#include <chrono>
#include <thread>

using workshop::concurrency::BoundedQueue;
using namespace std::chrono_literals;

TEST_CASE("items leave the queue in the order they came") {
    BoundedQueue<int> queue{3};

    queue.push(1);
    queue.push(2);
    queue.push(3);

    CHECK(queue.pop() == 1);
    CHECK(queue.pop() == 2);
    CHECK(queue.pop() == 3);
}

TEST_CASE("try_push refuses an item when the queue is full") {
    BoundedQueue<int> queue{1};

    CHECK(queue.try_push(1));
    CHECK_FALSE(queue.try_push(2));
    CHECK(queue.size() == 1);
}

TEST_CASE("push waits for a free slot") {
    BoundedQueue<int> queue{1};
    queue.push(1);

    std::atomic<bool> pushed{false};
    std::jthread producer{[&] {
        queue.push(2);
        pushed = true;
    }};

    std::this_thread::sleep_for(50ms);
    CHECK_FALSE(pushed);

    CHECK(queue.pop() == 1);
    producer.join();
    CHECK(pushed);
    CHECK(queue.pop() == 2);
}

TEST_CASE("pop waits for an item") {
    BoundedQueue<int> queue{1};

    std::jthread producer{[&] {
        std::this_thread::sleep_for(50ms);
        queue.push(42);
    }};

    CHECK(queue.pop() == 42);
}
