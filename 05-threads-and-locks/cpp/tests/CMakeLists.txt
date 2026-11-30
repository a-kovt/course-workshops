include(FetchContent)

FetchContent_Declare(Catch2
    URL https://github.com/catchorg/Catch2/archive/refs/tags/v3.16.1.tar.gz
    SYSTEM
    FIND_PACKAGE_ARGS 3)
FetchContent_MakeAvailable(Catch2)

add_executable(workshop_tests
    bounded_queue_test.cpp
    thread_pool_test.cpp
    philosophers_test.cpp)
target_link_libraries(workshop_tests
    PRIVATE
        workshop::concurrency
        workshop::philosophers
        Catch2::Catch2WithMain)

include(Catch)
catch_discover_tests(workshop_tests)
