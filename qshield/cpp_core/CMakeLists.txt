# Alternative to build_native.py for people who prefer CMake.
#   cmake -S cpp_core -B build && cmake --build build --config Release
# The library is portable by default; QS_NATIVE tunes it for this CPU.
cmake_minimum_required(VERSION 3.16)
project(qshield_pqc_core VERSION 3.0.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_VISIBILITY_PRESET hidden)

option(QS_NATIVE "Optimise for the build machine (not portable)" OFF)
option(QS_OPENMP "Use OpenMP threads" OFF)
option(QS_STRICT "Treat warnings as errors" OFF)

add_library(qshield_pqc_core SHARED
    keccak_and_aes_gcm.cpp
    sha2_and_hash_api.cpp
    ml_kem_fips203.cpp
    ml_dsa_fips204.cpp
    slh_dsa_fips205.cpp
    hybrid_envelope_engine.cpp
    bitcoin_secp256k1.cpp
)
target_include_directories(qshield_pqc_core PRIVATE ${CMAKE_CURRENT_SOURCE_DIR})

if(MSVC)
    target_compile_options(qshield_pqc_core PRIVATE /utf-8 /W4 /permissive- /EHsc)
    if(QS_NATIVE)
        target_compile_options(qshield_pqc_core PRIVATE /arch:AVX2)
    endif()
    if(QS_STRICT)
        target_compile_options(qshield_pqc_core PRIVATE /WX)
    endif()
    target_link_libraries(qshield_pqc_core PRIVATE bcrypt)
else()
    target_compile_options(qshield_pqc_core PRIVATE -Wall -Wextra)
    if(QS_NATIVE)
        target_compile_options(qshield_pqc_core PRIVATE -march=native)
    endif()
    if(QS_STRICT)
        target_compile_options(qshield_pqc_core PRIVATE -Werror)
    endif()
    if(WIN32)
        target_link_libraries(qshield_pqc_core PRIVATE bcrypt)
    endif()
endif()

if(QS_OPENMP)
    find_package(OpenMP REQUIRED)
    target_link_libraries(qshield_pqc_core PRIVATE OpenMP::OpenMP_CXX)
endif()
