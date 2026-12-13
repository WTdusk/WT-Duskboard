#pragma once
#include "MorphConvolver.h"
#include <filesystem>
#include <functional>
#include <memory>

namespace pedal {
class IRPedal {
  public:
    struct Controls { int type=8; float decay=.5f,tone=.5f,secondary=0,mod=.3f,mix=.3f; };
    IRPedal();
    ~IRPedal();
    void load(const std::filesystem::path &folder,const std::filesystem::path &manifest,
              const std::function<bool(int)> &progress={},int initialType=8);
    int loadedType() const { return activeType; }
    double tailSeconds() const;
    void process(const float *l,const float *r,float *ol,float *orr,int count,const Controls &controls);
  private:
    struct Data;
    struct Runtime;
    std::shared_ptr<const Data> data;
    std::unique_ptr<Runtime> runtime;
    int activeType=8;
};
} // namespace pedal
