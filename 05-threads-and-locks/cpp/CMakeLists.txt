cmake_minimum_required(VERSION 3.30)

project(threads_and_locks
    VERSION 1.0.0
    DESCRIPTION "A thread pool and the dining philosophers"
    LANGUAGES CXX)

include(CTest)
include(cmake/ProjectOptions.cmake)

add_subdirectory(libs/concurrency)
add_subdirectory(libs/philosophers)
add_subdirectory(libs/observability)
add_subdirectory(apps)

if(BUILD_TESTING)
    add_subdirectory(tests)
endif()
