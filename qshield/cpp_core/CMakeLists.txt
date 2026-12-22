cmake_minimum_required(VERSION 3.16)
project(qshield_pqc_core VERSION 2.0.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(OpenMP)

add_library(qshield_pqc_core SHARED
    keccak_and_aes_gcm.cpp
    ml_kem_fips203.cpp
    ml_dsa_fips204.cpp
    slh_dsa_fips205.cpp
    hybrid_envelope_engine.cpp
    threat_and_cbom_accel.cpp
    bitcoin_secp256k1_pqc_engine.cpp
)

target_include_directories(qshield_pqc_core PRIVATE ${CMAKE_CURRENT_SOURCE_DIR})

if(MSVC)
    target_compile_options(qshield_pqc_core PRIVATE /utf-8 /W4 /WX /O2 /arch:AVX2 /openmp /EHsc)
    target_link_libraries(qshield_pqc_core PRIVATE bcrypt)
else()
    target_compile_options(qshield_pqc_core PRIVATE -O3 -Wall -Wextra -Werror)
    if(CMAKE_SYSTEM_PROCESSOR MATCHES "x86_64|AMD64")
        target_compile_options(qshield_pqc_core PRIVATE -mavx2 -mfma)
    endif()
    if(OpenMP_CXX_FOUND)
        target_link_libraries(qshield_pqc_core PRIVATE OpenMP::OpenMP_CXX)
    endif()
    if(WIN32)
        target_link_libraries(qshield_pqc_core PRIVATE bcrypt)
    endif()
endif()
