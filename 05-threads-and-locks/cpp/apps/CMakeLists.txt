add_executable(pool_demo pool_demo.cpp)
target_link_libraries(pool_demo PRIVATE workshop::concurrency workshop::observability)

add_executable(dining_philosophers dining_philosophers.cpp)
target_link_libraries(dining_philosophers PRIVATE workshop::philosophers workshop::observability)
