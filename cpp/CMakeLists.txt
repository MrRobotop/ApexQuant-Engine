cmake_minimum_required(VERSION 3.20)
project(apex_execution LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

add_library(apex_execution src/execution.cpp)
target_include_directories(apex_execution PUBLIC include)

add_executable(apex_execution_tests tests/execution_tests.cpp)
target_link_libraries(apex_execution_tests PRIVATE apex_execution)

enable_testing()
add_test(NAME apex_execution_tests COMMAND apex_execution_tests)
