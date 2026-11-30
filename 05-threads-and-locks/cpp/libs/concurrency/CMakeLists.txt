add_library(workshop_concurrency
    src/thread_pool.cpp)
add_library(workshop::concurrency ALIAS workshop_concurrency)

target_include_directories(workshop_concurrency PUBLIC include)
target_link_libraries(workshop_concurrency PUBLIC workshop::options)
