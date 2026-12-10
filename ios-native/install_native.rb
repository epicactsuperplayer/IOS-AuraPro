require 'xcodeproj'
require 'fileutils'

abort 'Usage: ruby install_native.rb path/to/aura.xcodeproj path/to/AuraNativePlayer.m' unless ARGV.length == 2
project_path = File.expand_path(ARGV[0])
source_path = File.expand_path(ARGV[1])
abort "Missing project: #{project_path}" unless File.directory?(project_path)
abort "Missing native source: #{source_path}" unless File.file?(source_path)
project = Xcodeproj::Project.open(project_path)
targets = project.targets.select { |t| t.product_type == 'com.apple.product-type.application' }
abort "Expected one iOS app target, got #{targets.map(&:name)}" unless targets.length == 1
target = targets.first
root = File.dirname(project_path)
dest = File.join(root, 'AuraNativePlayer.m')
FileUtils.cp(source_path, dest) unless source_path == dest
ref = project.main_group.files.find { |f| f.path == 'AuraNativePlayer.m' }
ref ||= project.main_group.new_file('AuraNativePlayer.m', :group)
file = target.source_build_phase.files.find { |f| f.file_ref == ref }
file ||= target.source_build_phase.add_file_reference(ref, true)
file.settings ||= {}
flags = file.settings['COMPILER_FLAGS'].to_s.split
flags.delete('-fno-objc-arc')
flags << '-fobjc-arc' unless flags.include?('-fobjc-arc')
file.settings['COMPILER_FLAGS'] = flags.join(' ')
%w[AVFoundation AVFAudio MediaPlayer CoreMedia UIKit Foundation].each do |name|
  next if target.frameworks_build_phase.files.any? { |f| File.basename(f.file_ref&.path.to_s) == "#{name}.framework" }
  path = "System/Library/Frameworks/#{name}.framework"
  fw = project.frameworks_group.files.find { |f| f.path == path }
  fw ||= project.frameworks_group.new_file(path, :sdk_root)
  target.frameworks_build_phase.add_file_reference(fw, true)
end
project.save
puts "Native Aura audio compiled into target #{target.name}"
